# Fake cgi module for Python 3.13 (since stdlib removed it)
def parse_header(line):
    parts = line.split(";")
    key = parts[0].strip()
    params = {}
    for item in parts[1:]:
        if "=" in item:
            k, v = item.strip().split("=", 1)
            params[k] = v.strip('"')
    return key, params
