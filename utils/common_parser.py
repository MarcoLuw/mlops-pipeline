# common_args.py
import argparse


def get_common_parser():
    parser = argparse.ArgumentParser(add_help=False)

    parser.add_argument(
        "--api-url",
        type=str,
        required=True,
        help="API URL endpoint",
    )

    parser.add_argument(
        "--dex-username",
        type=str,
        required=True,
        help="Dex username",
    )

    parser.add_argument(
        "--dex-password",
        type=str,
        required=True,
        help="Dex password",
    )

    parser.add_argument(
        "--dex-auth-type",
        type=str,
        default="local",
        help="Dex authentication type (default: local)",
    )

    parser.add_argument(
        "--skip-tls-verify",
        action="store_true",
        help="Skip TLS verification (default: False)",
    )

    return parser
