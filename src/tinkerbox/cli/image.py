import argparse
import json
import sys
from typing import Any

import tinkerbox.cli.profile
import tinkerbox.image
from tinkerbox import APP_ID
from tinkerbox.cli import formatting
from tinkerbox.profile import ProfileKind, ProfileParsingError
from tinkerbox.profile.image import ImageOverride, ImageProfile, PullPolicy
from tinkerbox.utils import normalize_string_list


def setup_argparse(parser: argparse.ArgumentParser):
    commands = parser.add_subparsers(
        dest="command",
        required=True,
        title="image commands",
        metavar="COMMAND",
    )

    cmd = commands.add_parser(
        "build", aliases=["bd"], help="build an image from profile"
    )
    add_build_args(cmd)
    cmd.set_defaults(func=build_image)

    cmd = commands.add_parser("profile", aliases=["pr"], help="manage image profile")
    tinkerbox.cli.profile.setup_argparse(cmd)

    cmd = commands.add_parser("remove", aliases=["rm"], help="remove an image")
    cmd.add_argument("image", nargs="+", help="image to remove")
    cmd.set_defaults(func=remove_image)

    cmd = commands.add_parser("list", aliases=["ls"], help="list images")
    cmd.add_argument("--json", "-j", action="store_true", help="output as JSON")
    cmd.add_argument("--names-only", "-n", action="store_true", help="show only names")
    cmd.add_argument(
        "--no-headers", action="store_true", help="do not output column headers"
    )
    cmd.set_defaults(func=list_images)


def add_build_args(parser: argparse.ArgumentParser):
    parser.add_argument("--keep-tmp", action="store_true", help="keep temporary files")
    parser.add_argument("--profile", "-P", action="append", help="profile to use")
    parser.add_argument("name", help="image name")
    add_image_profile_args(parser)


def add_image_profile_args(parser: argparse.ArgumentParser):
    parser.add_argument("--from", "-f", help="base image")
    parser.add_argument(
        "--pull",
        "-p",
        help="pull image policy. The default is missing",
        choices=list(PullPolicy.all_values()),
    )
    parser.add_argument("--user", "-u", help="user name (host user name by default)")
    parser.add_argument(
        "--home", help="set user's home directory (same as host's by default)"
    )
    parser.add_argument(
        "--add",
        "-a",
        action="append",
        help="add a file to the image",
        metavar="[HOST-PATH:]CONTAINER-PATH[:[chown=USER,][chmod=MODE]]",
    )
    parser.add_argument(
        "--run",
        "-r",
        action="append",
        help="run a command inside the image",
        metavar="[USER:]COMMAND",
    )
    parser.add_argument(
        "--env",
        "-e",
        action="append",
        help="set an environment variable",
        metavar="KEY=VAL",
    )
    parser.add_argument("--entrypoint", help="set the image entry point")
    parser.add_argument("--cmd", help="set the image command")
    parser.add_argument(
        "--override",
        metavar="{" + ",".join(ImageOverride.all_values()) + "}",
        action="append",
        help="override inherited configuration for the specified options, replacing rather than merging lists, sets and maps",
    )


def profile_opts_from_cli_args(args: argparse.Namespace) -> dict["str", Any]:
    update_image_args = [
        "extends",
        "from",
        "pull",
        "name",
        "user",
        "home",
        "add",
        "run",
        "env",
        "entrypoint",
        "cmd",
        "override",
    ]
    return {k: v for k, v in vars(args).items() if k in update_image_args}


def list_images(args: argparse.Namespace):
    image_list = tinkerbox.image.list_images()

    if args.names_only and args.json:
        sys.stdout.write(json.dumps([formatting.name_or_id(img) for img in image_list]))
        sys.stdout.write("\n")
    elif args.names_only:
        for image in image_list:
            name = formatting.name_or_id(image)
            sys.stdout.write(f"{name}\n")
    elif args.json:
        sys.stdout.write(json.dumps(image_list, indent=2))
        sys.stdout.write("\n")
    else:
        table = formatting.Table()

        if not args.no_headers:
            table.add_row(("NAME", "FROM", "SIZE", "CONTAINERS"))

        for image in image_list:
            name = formatting.name_or_id(image, max_id_length=12)
            from_image = "-"
            if profile := image.get("Labels", {}).get(f"{APP_ID}.profile"):
                try:
                    profile_obj = json.loads(profile)
                except (json.JSONDecodeError, ValueError) as exc:
                    raise ProfileParsingError(
                        kind=ProfileKind.IMAGE,
                        source=f"image:{name}",
                        msg=str(exc),
                    ) from exc
                profile = ImageProfile.from_object(
                    profile_obj,
                    profile_source=f"image:{name}",
                )
                if profile.from_image:
                    from_image = profile.from_image
            if (size_bytes := image.get("Size", None)) and isinstance(size_bytes, int):
                size = formatting.format_size(size_bytes)
            else:
                size = "-"
            num_containers = str(image.get("Containers", "-"))
            table.add_row((name, from_image, size, num_containers))
        for line in table.format():
            sys.stdout.write(line)
            sys.stdout.write("\n")


def build_image(args: argparse.Namespace):
    obj = profile_opts_from_cli_args(args)
    profile = ImageProfile.from_object(obj, profile_source="command line")
    if args.profile:
        profile.extends = normalize_string_list(args.profile)
    else:
        profile.extends = ["default"]

    tinkerbox.image.build_image(profile, keep_tmp=args.keep_tmp)


def remove_image(args: argparse.Namespace):
    tinkerbox.image.remove_images(args.image)
