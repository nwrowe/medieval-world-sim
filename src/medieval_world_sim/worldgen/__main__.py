"""Generate a reproducible atlas for inspection without changing existing saves."""
import argparse
import json
from pathlib import Path

from . import generate_world
from .render import render_svg
from .inspect import render_inspector_html
from .history_view import render_history_html
from .history_text import render_chronicle
from .resource_report import render_resource_json, render_resource_markdown
from .content import export_content_template, load_content


def main():
    parser = argparse.ArgumentParser(description="Generate a seed-based Oathmere world atlas")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--width", type=int, default=80)
    parser.add_argument("--height", type=int, default=64)
    parser.add_argument("--cities", type=int, default=12)
    parser.add_argument("--sites", type=int, default=45)
    parser.add_argument("--cell-km", type=float, default=3.0)
    parser.add_argument("--output", type=Path, default=Path("world-atlas"))
    parser.add_argument("--content", type=Path,
                        help="Optional editable world-content JSON (names, sites, events)")
    parser.add_argument("--continuous-preview", action="store_true",
                        help="Also export a continuous terrain SVG and interactive comparison studio")
    parser.add_argument("--road-overrides", type=Path,
                        help="Explicit candidate road paths; also enables the organic comparison studio")
    args = parser.parse_args()
    if args.road_overrides and args.content:
        parser.error("Review road overrides before applying authored content")
    authored = load_content(args.content) if args.content else None
    world = generate_world(args.seed, args.width, args.height, args.cities,
                           args.sites, args.cell_km, content=authored)
    original = None
    if args.road_overrides:
        from .refine import apply_road_overrides
        original = world
        world = apply_road_overrides(world, json.loads(args.road_overrides.read_text(encoding="utf-8")))
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "world.json").write_text(json.dumps(world.to_dict(), indent=2), encoding="utf-8")
    template = authored if authored is not None else export_content_template(world)
    (args.output / "world-content.template.json").write_text(
        json.dumps(template, indent=2, ensure_ascii=False), encoding="utf-8")
    svg = render_svg(world)
    (args.output / "atlas.svg").write_text(svg, encoding="utf-8")
    (args.output / "atlas.html").write_text(render_inspector_html(world, svg), encoding="utf-8")
    if args.continuous_preview or original is not None:
        # Use a single comparison SVG, with the legacy terrain and grid
        # underneath switchable layers. The underlying atlas is unchanged.
        comparison = render_svg(world, compare=True, organic=original is not None, original=original)
        (args.output / "atlas-studio.html").write_text(
            render_inspector_html(world, comparison, comparison=True, refined=original is not None), encoding="utf-8")
        # Export a raster-sharing standalone SVG with hidden comparison groups
        # intact so the default view matches the studio exactly.
        (args.output / "atlas-continuous.svg").write_text(comparison, encoding="utf-8")
        print(f"Saved {args.output / 'atlas-studio.html'} and {args.output / 'atlas-continuous.svg'}")
    (args.output / "history.html").write_text(render_history_html(world, svg),
                                               encoding="utf-8")
    (args.output / "chronicle.md").write_text(render_chronicle(world),
                                              encoding="utf-8")
    (args.output / "town-resources.json").write_text(render_resource_json(world),
                                                     encoding="utf-8")
    (args.output / "town-resources.md").write_text(render_resource_markdown(world),
                                                   encoding="utf-8")
    print(f"World seed {args.seed}: {len(world.settlements)} settlements, "
          f"{len(world.roads)} roads, {len(world.sites)} exploration sites")
    print(f"Water survey: {sum(t.waterbody == 'lake' for t in world.tiles)} lake hexes, "
          f"{len(world.waterways)} navigable networks, "
          f"{len(world.landmarks)} strategic landmarks")
    print(f"History: {len(world.history.eras)} eras, {len(world.history.ruins)} "
          "historical ruins and abandoned hamlets")
    print(f"Saved {args.output / 'world.json'}, {args.output / 'atlas.svg'}, "
          f"{args.output / 'atlas.html'}, {args.output / 'history.html'}, "
          f"{args.output / 'chronicle.md'}, {args.output / 'town-resources.md'}, "
          f"{args.output / 'town-resources.json'} and the editable world-content template")


if __name__ == "__main__":
    main()
