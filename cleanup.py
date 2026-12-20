"""Run the per-user desktop uninstaller's cleanup step."""
import sys

if __name__ == "__main__":
    if sys.argv[1:] == ["--remove-signin"]:
        from hushcrew.operations.signin import remove
        remove(uninstall=True)
    elif len(sys.argv) == 1:
        from hushcrew.operations.cleanup import cli
        cli()
    else:
        sys.exit("Unexpected cleanup arguments.")
