cask "gem-dashboard" do
  version "2.6.0"
  sha256 "f9faa5d79753c3c68d23434142485c552e0332972ddef6260fb636cea898547c"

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
