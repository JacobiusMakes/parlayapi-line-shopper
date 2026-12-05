class ParlayLineShopper < Formula
  include Language::Python::Shebang

  desc "Compare complete sportsbook moneylines in a saved match or API response"
  homepage "https://github.com/JacobiusMakes/parlayapi-line-shopper"
  url "https://github.com/JacobiusMakes/parlayapi-line-shopper/releases/download/v1.1.0/parlayapi_line_shopper-1.1.0.tar.gz"
  sha256 "a50d33c27020df6f8c912b8d3d67dd1f931335d692df3ad1d7ac5cfe2f49dc57"
  license "MIT"

  depends_on "python@3.14"

  resource "soccer-example" do
    url "https://github.com/JacobiusMakes/parlayapi-line-shopper/releases/download/v1.1.0/harbour-athletic.json"
    sha256 "7b7cd0b11cbe7898f718e636f92610615d35642b4510667245c1aa61c14b3f72"
  end

  def install
    rewrite_shebang detected_python_shebang, "line_shopper.py"
    bin.install "line_shopper.py" => "parlay-line-shopper"
    resource("soccer-example").stage do
      pkgshare.install "harbour-athletic.json"
    end
  end

  test do
    require "json"
    report = JSON.parse(shell_output("#{bin}/parlay-line-shopper --example --json --decimal"))
    outcomes = report.fetch("games").first.fetch("markets").fetch("h2h").fetch("outcomes")
    comets = outcomes.find { |row| row.fetch("name") == "Comets" }
    assert_equal({ "book" => "south", "price" => 2.05 }, comets.fetch("best"))

    match = pkgshare/"harbour-athletic.json"
    incomplete = JSON.parse(shell_output("#{bin}/parlay-line-shopper --input #{match} --json", 1))
    assert_empty incomplete.fetch("games")
  end
end
