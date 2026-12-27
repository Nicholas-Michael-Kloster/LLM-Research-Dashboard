cask "gem-dashboard" do
  version "2.6.4"
  sha256 "873dcd374dcfe19c146580e01a974ce82e4108d95faaeb64766717e042493cf4"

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
