cask "gem-dashboard" do
  version "2.0.0"
  sha256 "b61f4d7b0d9974a9f74c7dc6c01e6920063c3d5eb927a6e57d9a7aee1d0d90f4"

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
