"""
CLI entry point.

Subcommands mirror the five pipeline stages plus a shortcut `run` that
executes all stages in order.

Usage:
    python -m src.cli run briefs/example.yaml [--provider mock|openai|compat|firefly]
    python -m src.cli generate briefs/example.yaml
    python -m src.cli compose briefs/example.yaml
    python -m src.cli export output/my-campaign/
    python -m src.cli check output/my-campaign/
    python -m src.cli dashboard
"""
from __future__ import annotations
import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def _provider(name: str):
    from src.providers import get_provider
    return get_provider(name)


def _brief(path: str):
    from src.models import load_brief
    return load_brief(path)


def _assets_dir() -> Path:
    return Path(__file__).parent.parent / "assets"


def _output_dir() -> Path:
    return Path(__file__).parent.parent / "output"


def _snapshot_brief(brief_path: str, campaign_out: Path) -> None:
    """Copy the source brief YAML into the campaign's output dir as
    brief.yaml. The dashboard's reject-routing reruns need to find the exact
    brief that produced a campaign — guessing by matching brief.slug() against
    whatever happens to be in briefs/ at rerun time is fragile (a renamed or
    deleted brief file, or two briefs with the same campaign name, silently
    point a rerun at the wrong brief). A snapshot makes that lookup exact."""
    campaign_out.mkdir(parents=True, exist_ok=True)
    dest = campaign_out / "brief.yaml"
    if not dest.exists():
        import shutil
        shutil.copy(brief_path, dest)


def cmd_run(args: argparse.Namespace) -> None:
    from src.pipeline import run_pipeline
    brief = _brief(args.brief)
    provider = _provider(args.provider)
    _snapshot_brief(args.brief, _output_dir() / brief.slug())
    report = run_pipeline(
        brief,
        provider,
        _output_dir(),
        _assets_dir(),
        from_stage=args.from_stage,
        force=args.force,
        progress_cb=print,
    )
    print(f"\nDone. Run report: output/{brief.slug()}/run_report.json")


def cmd_generate(args: argparse.Namespace) -> None:
    from src.stages.generate import stage_generate
    brief = _brief(args.brief)
    provider = _provider(args.provider)
    out = _output_dir() / brief.slug()
    _snapshot_brief(args.brief, out)
    report = stage_generate(brief, provider, out, _assets_dir(), force=args.force)
    for slug, info in report.items():
        print(f"  {slug}: {info['status']} -> {info['hero_path']}")


def cmd_compose(args: argparse.Namespace) -> None:
    from src.pipeline import run_pipeline
    brief = _brief(args.brief)
    provider = _provider(args.provider)
    _snapshot_brief(args.brief, _output_dir() / brief.slug())
    run_pipeline(
        brief, provider, _output_dir(), _assets_dir(),
        from_stage="compose", force=args.force, progress_cb=print,
    )


def cmd_export(args: argparse.Namespace) -> None:
    from src.stages.export import stage_export
    out_dir = Path(args.output_dir)
    written = stage_export(out_dir)
    for p in written:
        print(f"  Exported: {p}")


def cmd_check(args: argparse.Namespace) -> None:
    from src.models import load_brief
    from src.stages.check import stage_check
    brief = _brief(args.brief)
    out_dir = _output_dir() / brief.slug()
    report = stage_check(brief, out_dir, {}, {}, None)
    import json
    print(json.dumps(report, indent=2))


def cmd_dashboard(args: argparse.Namespace) -> None:
    import uvicorn
    from src.dashboard import create_app
    app = create_app(_output_dir(), _assets_dir())
    uvicorn.run(app, host="127.0.0.1", port=args.port, reload=False)


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="python -m src.cli",
        description="Creative Automation Pipeline CLI",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # run (all stages)
    p_run = sub.add_parser("run", help="Run all pipeline stages")
    p_run.add_argument("brief", help="Path to brief YAML")
    p_run.add_argument("--provider", default=os.environ.get("PROVIDER", "mock"),
                       choices=["mock", "openai", "compat", "firefly"])
    p_run.add_argument("--from-stage", dest="from_stage", default="generate",
                       choices=["generate", "compose", "write_psd", "export", "check"])
    p_run.add_argument("--force", action="store_true", help="Overwrite existing PSDs")
    p_run.set_defaults(func=cmd_run)

    # generate
    p_gen = sub.add_parser("generate", help="Generate hero images only")
    p_gen.add_argument("brief")
    p_gen.add_argument("--provider", default=os.environ.get("PROVIDER", "mock"),
                       choices=["mock", "openai", "compat", "firefly"])
    p_gen.add_argument("--force", action="store_true")
    p_gen.set_defaults(func=cmd_generate)

    # compose
    p_cmp = sub.add_parser("compose", help="Compose + write PSDs (requires heroes)")
    p_cmp.add_argument("brief")
    p_cmp.add_argument("--provider", default=os.environ.get("PROVIDER", "mock"),
                       choices=["mock", "openai", "compat", "firefly"])
    p_cmp.add_argument("--force", action="store_true")
    p_cmp.set_defaults(func=cmd_compose)

    # export
    p_exp = sub.add_parser("export", help="Flatten PSDs → JPGs (human round-trip stage)")
    p_exp.add_argument("output_dir", help="Path to campaign output directory")
    p_exp.set_defaults(func=cmd_export)

    # check
    p_chk = sub.add_parser("check", help="Compliance checks + run_report.json")
    p_chk.add_argument("brief")
    p_chk.set_defaults(func=cmd_check)

    # dashboard
    p_dash = sub.add_parser("dashboard", help="Start review dashboard")
    p_dash.add_argument("--port", type=int, default=8000)
    p_dash.set_defaults(func=cmd_dashboard)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
