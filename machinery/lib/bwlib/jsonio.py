"""Every record read goes through the vendored duplicate-rejecting loader."""
import jsonload


def load_json(path):
    return jsonload.load(path)


def loads_json(text):
    return jsonload.loads(text)
