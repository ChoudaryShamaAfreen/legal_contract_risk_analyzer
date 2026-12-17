"""Render the fictional high-risk freelance sample using the application exporter."""
from backend.app.analysis import screen
from backend.app.config import ROOT
from backend.app.extraction import extract
from backend.app.reports import report


def main():
    path = ROOT / "sample_contracts/freelance-risky.txt"
    result = screen(extract(path.name,path.read_bytes()),path.name,"freelancer","auto","India")
    out = ROOT / "output/pdf/sample-contract-analysis.pdf"
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_bytes(report(result,"pdf")[0])
    print(out)


if __name__ == "__main__":
    main()
