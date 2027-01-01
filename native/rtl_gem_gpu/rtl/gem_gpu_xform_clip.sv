// Nuclide Research ||| - GEM-G1 Fixed-Point NDC->RC Transform & Hardware Bounds Guard
// Implements:
//   1. Zero-divider fixed-point NDC (0..32767, bottom-left origin) -> RC (top-left)
//   2. Aspect-ratio Y-radius scaler for circular GDPs (Balma & Fitler p. 210)
//   3. Always-on hardware VRAM bounds clamp [0..W-1, 0..H-1] that can NEVER be bypassed
//      even when vs_clip == 0 (prevents Balma & Fitler pp. 140, 151 memory crash!)
//   4. User vs_clip rectangle AND 16-rect AES Window Scissor List enforcement.

module gem_gpu_xform_clip (
  input  logic [1:0]  coord_mode_i, // 0 = NDC, 2 = RC
  input  logic [11:0] vram_w_i,
  input  logic [11:0] vram_h_i,
  input  logic [11:0] aspect_q8_i,  // Q4.8 pixel_w_um / pixel_h_um (256 = 1:1)

  // Coordinate transform input/output (signed 16-bit)
  input  logic [15:0] in_x_i,
  input  logic [15:0] in_y_i,
  input  logic [15:0] in_xrad_i,
  output logic [15:0] out_x_o,
  output logic [15:0] out_y_o,
  output logic [15:0] out_yrad_o,

  // Always-on bounds guard + clip + scissor predicate
  input  logic [15:0] px_i,
  input  logic [15:0] py_i,
  input  logic        clip_en_i,
  input  logic [11:0] clip_x0_i,
  input  logic [11:0] clip_y0_i,
  input  logic [11:0] clip_x1_i,
  input  logic [11:0] clip_y1_i,
  input  logic        sc_allow_i,
  output logic        in_vram_o,
  output logic        pixel_allow_o,
  output logic        clip_reject_o
);

  logic [11:0] w_m1;
  logic [11:0] h_m1;
  logic signed [31:0] nx_clamped;
  logic signed [31:0] ny_clamped;
  logic signed [31:0] x_prod;
  logic signed [31:0] y_prod;
  logic signed [31:0] y_scaled;
  logic [31:0]        r_prod;
  logic [15:0]        abs_xrad;

  logic               in_user_clip;

  always_comb begin
    w_m1 = (vram_w_i > 12'd0) ? (vram_w_i - 12'd1) : 12'd0;
    h_m1 = (vram_h_i > 12'd0) ? (vram_h_i - 12'd1) : 12'd0;

    // Clamp NDC input to [0..32767] for monotonic [0..W-1] mapping
    if ($signed(in_x_i) < 0)          nx_clamped = 32'sd0;
    else if ($signed(in_x_i) > 32767) nx_clamped = 32'sd32767;
    else                              nx_clamped = {{16{in_x_i[15]}}, in_x_i};

    if ($signed(in_y_i) < 0)          ny_clamped = 32'sd0;
    else if ($signed(in_y_i) > 32767) ny_clamped = 32'sd32767;
    else                              ny_clamped = {{16{in_y_i[15]}}, in_y_i};

    // Exact fixed-point round((ndc * (W-1)) / 32767) using 32767 ~= 32768 with top-endpoint exactness
    x_prod   = (nx_clamped * $signed({20'd0, w_m1})) + 32'sd16384;
    y_prod   = (ny_clamped * $signed({20'd0, h_m1})) + 32'sd16384;
    y_scaled = (ny_clamped == 32'sd32767) ? $signed({20'd0, h_m1}) : (y_prod >>> 15);

    if (coord_mode_i == 2'd0) begin
      out_x_o = (nx_clamped == 32'sd32767) ? {4'd0, w_m1} : x_prod[30:15];
      out_y_o = {4'd0, h_m1} - y_scaled[15:0];
    end else begin
      out_x_o = in_x_i;
      out_y_o = in_y_i;
    end

    // Aspect-ratio Y radius scaling: round(|xrad| * aspect_q8 / 256)
    abs_xrad   = in_xrad_i[15] ? (~in_xrad_i + 16'd1) : in_xrad_i;
    r_prod     = ({16'd0, abs_xrad} * {20'd0, aspect_q8_i}) + 32'd128;
    out_yrad_o = r_prod[23:8];

    // Always-on hardware VRAM bounds guard (cannot be disabled by software)
    in_vram_o = ($signed(px_i) >= 16'sd0) &&
                ($signed(px_i) < $signed({4'd0, vram_w_i})) &&
                ($signed(py_i) >= 16'sd0) &&
                ($signed(py_i) < $signed({4'd0, vram_h_i}));

    // User vs_clip rectangle
    if (!clip_en_i) begin
      in_user_clip = 1'b1;
    end else begin
      in_user_clip = ($signed(px_i) >= $signed({4'd0, clip_x0_i})) &&
                     ($signed(px_i) <= $signed({4'd0, clip_x1_i})) &&
                     ($signed(py_i) >= $signed({4'd0, clip_y0_i})) &&
                     ($signed(py_i) <= $signed({4'd0, clip_y1_i}));
    end

    pixel_allow_o = in_vram_o && in_user_clip && sc_allow_i;
    clip_reject_o = !pixel_allow_o;
  end

endmodule
