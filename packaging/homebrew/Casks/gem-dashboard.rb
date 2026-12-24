cask "gem-dashboard" do
  version "1.4.0"
  sha256 "3ec3e890d52e23669ccf159c37a7b16e0f63928e1a03d8170284906e9c17c98e"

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
