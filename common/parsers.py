import json

from rest_framework.exceptions import ParseError
from rest_framework.parsers import JSONParser


class JSONObjectParser(JSONParser):
    """Every JSON body is an object whose text can be stored."""

    def parse(self, stream, media_type=None, parser_context=None):
        data = super().parse(stream, media_type, parser_context)
        if not isinstance(data, dict):
            raise ParseError('Send the data as a JSON object.')
        try:
            json.dumps(data, ensure_ascii=False).encode()
        except UnicodeEncodeError as exc:  # half of an emoji, for example
            raise ParseError('The text has characters that cannot be saved.') from exc
        return data
