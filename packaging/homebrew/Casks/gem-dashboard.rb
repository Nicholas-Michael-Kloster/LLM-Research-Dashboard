cask "gem-dashboard" do
  version "2.1.0"
  sha256 "a154d4401e8a9fec301194b62685ce0a1b2dc12c90b12e1d3993b4e9033996f4"

  url "https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard/releases/download/v#{version}/GEM-LLM-Research-Dashboard-macOS-Universal.dmg"
  name "GEM: LLM Research Dashboard"
  desc "Native macOS Swift optical bench for multi-model black-box LLM steering and Halbwachs verification"
  homepage "https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard"

  depends_on macos: ">= :ventura"

  app "GEM.app"

  zap trash: [
    "~/Library/Application Support/GEM",
  ]
end
