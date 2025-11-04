from pathlib import Path
import typer
from utils import load_config, ensure_dir

app = typer.Typer(help="Simple validation report")

@app.command()
def main(config: str = typer.Option("configs/config.yaml", "--config")):
    cfg = load_config(config)
    out_md = Path(cfg["output"]["validation_report"])
    ensure_dir(out_md.parent)

    def count_lines(p: Path) -> int:
        if not p.exists(): return 0
        return sum(1 for _ in open(p, "r", encoding="utf-8"))

    arxiv = Path(cfg["output"]["arxiv_clean_json"])
    yt = Path(cfg["output"]["transcripts_json"])
    combo = Path(cfg["output"]["combined_json"])

    report = f"# Validation Report\n\n* arXiv cleaned records: {count_lines(arxiv)}\n* transcripts records:   {count_lines(yt)}\n* combined records:      {count_lines(combo)}\n"
    out_md.write_text(report, encoding="utf-8")
    typer.echo("Wrote validation report.")

if __name__ == "__main__":
    app()