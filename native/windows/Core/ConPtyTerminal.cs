using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using Microsoft.Win32.SafeHandles;

namespace GemWindows.Core;

public sealed class ConPtyTerminal : IDisposable
{
    private static readonly Regex AnsiRegex = new(@"\x1B\[[0-9;?]*[ -/]*[@-~]|\x1B\][^\x07]*\x07|\r", RegexOptions.Compiled);

    private IntPtr _hPC = IntPtr.Zero;
    private SafeFileHandle? _inWrite;
    private SafeFileHandle? _outRead;
    private FileStream? _ptyIn;
    private FileStream? _ptyOut;
    private IntPtr _processHandle = IntPtr.Zero;
    private Process? _fallbackProc;
    private readonly CancellationTokenSource _cts = new();

    public bool IsAlive { get; private set; }
    public bool UsingConPty { get; private set; }
    public event Action<string>? OutputReceived;

    public ConPtyTerminal(string sessionDir, string workingDir)
    {
        if (!TryStartConPty(sessionDir, workingDir))
        {
            StartFallbackProcess(sessionDir, workingDir);
        }
    }

    private bool TryStartConPty(string sessionDir, string workingDir)
    {
        try
        {
            var sa = new SECURITY_ATTRIBUTES { nLength = Marshal.SizeOf<SECURITY_ATTRIBUTES>(), bInheritHandle = true };
            if (!CreatePipe(out var inRead, out var inWrite, ref sa, 0)) return false;
            if (!CreatePipe(out var outRead, out var outWrite, ref sa, 0))
            {
                inRead.Dispose();
                inWrite.Dispose();
                return false;
            }

            var size = new COORD { X = 100, Y = 30 };
            int hr = CreatePseudoConsole(size, inRead, outWrite, 0, out _hPC);
            if (hr != 0 || _hPC == IntPtr.Zero)
            {
                inRead.Dispose();
                inWrite.Dispose();
                outRead.Dispose();
                outWrite.Dispose();
                return false;
            }

            IntPtr lpSize = IntPtr.Zero;
            InitializeProcThreadAttributeList(IntPtr.Zero, 1, 0, ref lpSize);
            IntPtr attrList = Marshal.AllocHGlobal(lpSize);
            try
            {
                if (!InitializeProcThreadAttributeList(attrList, 1, 0, ref lpSize)) return false;
                if (!UpdateProcThreadAttribute(attrList, 0, (IntPtr)PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE, _hPC, (IntPtr)IntPtr.Size, IntPtr.Zero, IntPtr.Zero))
                    return false;

                var si = new STARTUPINFOEX();
                si.StartupInfo.cb = Marshal.SizeOf<STARTUPINFOEX>();
                si.lpAttributeList = attrList;

                Environment.SetEnvironmentVariable("GEM_SESSION", sessionDir);
                string cmd = "powershell.exe -NoLogo -NoExit";
                bool created = CreateProcessW(
                    null,
                    cmd,
                    IntPtr.Zero,
                    IntPtr.Zero,
                    false,
                    EXTENDED_STARTUPINFO_PRESENT,
                    IntPtr.Zero,
                    workingDir,
                    ref si,
                    out var pi
                );
                DeleteProcThreadAttributeList(attrList);
                inRead.Dispose();
                outWrite.Dispose();
                if (!created)
                {
                    inWrite.Dispose();
                    outRead.Dispose();
                    ClosePseudoConsole(_hPC);
                    _hPC = IntPtr.Zero;
                    return false;
                }

                CloseHandle(pi.hThread);
                _processHandle = pi.hProcess;
                _inWrite = inWrite;
                _outRead = outRead;
                _ptyIn = new FileStream(_inWrite, FileAccess.Write, 4096, false);
                _ptyOut = new FileStream(_outRead, FileAccess.Read, 4096, false);
                IsAlive = true;
                UsingConPty = true;
                _ = Task.Run(() => ReadStreamLoop(_ptyOut, _cts.Token));
                return true;
            }
            finally
            {
                Marshal.FreeHGlobal(attrList);
            }
        }
        catch
        {
            return false;
        }
    }

    private void StartFallbackProcess(string sessionDir, string workingDir)
    {
        var psi = new ProcessStartInfo
        {
            FileName = "powershell.exe",
            Arguments = "-NoLogo -NoExit -Command -",
            WorkingDirectory = workingDir,
            UseShellExecute = false,
            RedirectStandardInput = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            CreateNoWindow = true,
        };
        psi.Environment["GEM_SESSION"] = sessionDir;
        _fallbackProc = Process.Start(psi);
        if (_fallbackProc is not null)
        {
            IsAlive = true;
            UsingConPty = false;
            _fallbackProc.OutputDataReceived += (_, e) =>
            {
                if (e.Data is not null) OutputReceived?.Invoke(Clean(e.Data + "\n"));
            };
            _fallbackProc.ErrorDataReceived += (_, e) =>
            {
                if (e.Data is not null) OutputReceived?.Invoke(Clean(e.Data + "\n"));
            };
            _fallbackProc.BeginOutputReadLine();
            _fallbackProc.BeginErrorReadLine();
        }
    }

    private async Task ReadStreamLoop(FileStream stream, CancellationToken ct)
    {
        byte[] buf = new byte[4096];
        try
        {
            while (!ct.IsCancellationRequested)
            {
                int n = await stream.ReadAsync(buf.AsMemory(0, buf.Length), ct);
                if (n <= 0) break;
                string chunk = Encoding.UTF8.GetString(buf, 0, n);
                OutputReceived?.Invoke(Clean(chunk));
            }
        }
        catch { }
        finally
        {
            IsAlive = false;
        }
    }

    private static string Clean(string raw) => AnsiRegex.Replace(raw, "");

    public void SendCommand(string command)
    {
        string line = command.EndsWith("\n", StringComparison.Ordinal) ? command : command + "\r\n";
        try
        {
            if (_ptyIn is not null)
            {
                byte[] bytes = Encoding.UTF8.GetBytes(line);
                _ptyIn.Write(bytes, 0, bytes.Length);
                _ptyIn.Flush();
            }
            else if (_fallbackProc is not null && !_fallbackProc.HasExited)
            {
                _fallbackProc.StandardInput.WriteLine(command);
                _fallbackProc.StandardInput.Flush();
            }
        }
        catch { }
    }

    public void SendInterrupt()
    {
        try
        {
            if (_ptyIn is not null)
            {
                _ptyIn.WriteByte(0x03);
                _ptyIn.Flush();
            }
        }
        catch { }
    }

    public void Dispose()
    {
        _cts.Cancel();
        IsAlive = false;
        try { _ptyIn?.Dispose(); } catch { }
        try { _ptyOut?.Dispose(); } catch { }
        try { _inWrite?.Dispose(); } catch { }
        try { _outRead?.Dispose(); } catch { }
        if (_hPC != IntPtr.Zero)
        {
            try { ClosePseudoConsole(_hPC); } catch { }
            _hPC = IntPtr.Zero;
        }
        if (_processHandle != IntPtr.Zero)
        {
            try { TerminateProcess(_processHandle, 0); CloseHandle(_processHandle); } catch { }
            _processHandle = IntPtr.Zero;
        }
        if (_fallbackProc is not null)
        {
            try { if (!_fallbackProc.HasExited) _fallbackProc.Kill(true); } catch { }
            _fallbackProc.Dispose();
            _fallbackProc = null;
        }
        _cts.Dispose();
    }

    private const uint EXTENDED_STARTUPINFO_PRESENT = 0x00080000;
    private const int PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE = 0x00020016;

    [StructLayout(LayoutKind.Sequential)]
    private struct COORD { public short X; public short Y; }

    [StructLayout(LayoutKind.Sequential)]
    private struct SECURITY_ATTRIBUTES
    {
        public int nLength;
        public IntPtr lpSecurityDescriptor;
        public bool bInheritHandle;
    }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    private struct STARTUPINFO
    {
        public int cb;
        public string? lpReserved;
        public string? lpDesktop;
        public string? lpTitle;
        public int dwX, dwY, dwXSize, dwYSize, dwXCountChars, dwYCountChars, dwFillAttribute, dwFlags;
        public short wShowWindow, cbReserved2;
        public IntPtr lpReserved2, hStdInput, hStdOutput, hStdError;
    }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    private struct STARTUPINFOEX
    {
        public STARTUPINFO StartupInfo;
        public IntPtr lpAttributeList;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct PROCESS_INFORMATION
    {
        public IntPtr hProcess, hThread;
        public int dwProcessId, dwThreadId;
    }

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool CreatePipe(out SafeFileHandle hReadPipe, out SafeFileHandle hWritePipe, ref SECURITY_ATTRIBUTES lpPipeAttributes, int nSize);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern int CreatePseudoConsole(COORD size, SafeFileHandle hInput, SafeFileHandle hOutput, uint dwFlags, out IntPtr phPC);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern void ClosePseudoConsole(IntPtr hPC);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool InitializeProcThreadAttributeList(IntPtr lpAttributeList, int dwAttributeCount, int dwFlags, ref IntPtr lpSize);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool UpdateProcThreadAttribute(IntPtr lpAttributeList, uint dwFlags, IntPtr Attribute, IntPtr lpValue, IntPtr cbSize, IntPtr lpPreviousValue, IntPtr lpReturnSize);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern void DeleteProcThreadAttributeList(IntPtr lpAttributeList);

    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    private static extern bool CreateProcessW(string? lpApplicationName, string lpCommandLine, IntPtr lpProcessAttributes, IntPtr lpThreadAttributes, bool bInheritHandles, uint dwCreationFlags, IntPtr lpEnvironment, string lpCurrentDirectory, ref STARTUPINFOEX lpStartupInfo, out PROCESS_INFORMATION lpProcessInformation);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool TerminateProcess(IntPtr hProcess, uint uExitCode);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool CloseHandle(IntPtr hObject);
}
