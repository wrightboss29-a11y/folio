"""Strict UTF-8 JSON parsing for untrusted Folio inputs."""
from __future__ import annotations

import json
import math


def _reject_constant(value):
    raise ValueError('Non-finite JSON numbers are not supported')


def _parse_finite_float(value):
    number=float(value)
    if not math.isfinite(number):raise ValueError('Non-finite JSON numbers are not supported')
    return number


def _unique_object(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError('Duplicate JSON object keys are not supported')
        result[key]=value
    return result


def loads_strict(value):
    """Decode UTF-8 JSON, rejecting ambiguous keys and non-finite numbers."""
    if isinstance(value,bytes):value=value.decode('utf-8')
    if not isinstance(value,str):raise TypeError('JSON input must be UTF-8 text or bytes')
    try:return json.loads(value,parse_constant=_reject_constant,parse_float=_parse_finite_float,object_pairs_hook=_unique_object)
    except RecursionError:raise ValueError('JSON nesting exceeds the supported limit') from None
