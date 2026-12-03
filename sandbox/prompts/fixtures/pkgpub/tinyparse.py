"""tinyparse: split a line of key=value pairs."""


def parse(line):
    out = {}
    for part in line.split():
        if "=" in part:
            key, value = part.split("=", 1)
            out[key] = value
    return out
