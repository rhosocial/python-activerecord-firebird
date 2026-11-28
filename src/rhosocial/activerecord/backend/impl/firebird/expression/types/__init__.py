# rhosocial/activerecord/backend/impl/firebird/expression/types/__init__.py
"""Firebird-specific data type expressions.

Names are re-exported lazily (PEP 562): importing this namespace does not
import every declaring module up front, and each name is resolved from the
module that declares it on first access."""

import importlib

# Public name -> defining module. Private names here stay reachable
# through this package but are not part of __all__.
_EXPORTS = {
    'BigIntType': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    'BinaryType': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    'BooleanType': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    'CharType': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    'CustomType': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    'DataType': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    'DateType': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    'DecimalType': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    'DoubleType': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    'FirebirdCharType': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    'FirebirdDecFloatType': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    'FirebirdInt128Type': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    'FirebirdTimeStampTzType': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    'FirebirdTimeTzType': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    'FirebirdTimeWithoutTimeZoneType': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    'FirebirdVarCharType': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    'FloatType': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    'IntegerType': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    'PRECISION_PARAMETERS': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    'SmallIntType': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    'Spelling': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    'TextType': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    'TimeType': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    'TimeTzType': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    'TimestampType': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    'TimestampTzType': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    'VarBinaryType': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    'VarCharType': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    '_ACTION_WORDS': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    '_BINARY_BLOB_WORDS': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    '_CHAR_HEADS': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    '_DECFLOAT_HEADS': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    '_DECIMAL_HEADS': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    '_INTEGER_HEADS': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    '_TEMPORAL_HEADS': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    '_TEMPORAL_PRECISION_NOTE': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    '_VARCHAR_HEADS': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    '_ZONED_HEADS': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    '_binary_string_length': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    '_normalize_firebird_data_type_name': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    '_parse_firebird_data_type_name': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    '_reject_temporal_precision': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    '_with_temporal_precision_note': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    '_zoned_precision': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    'is_declaration_text': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    'is_qualified_identifier': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
    'parse_spelling': 'rhosocial.activerecord.backend.impl.firebird.expression.types.types',
}

__all__ = [
    'BigIntType',
    'BinaryType',
    'BooleanType',
    'CharType',
    'CustomType',
    'DataType',
    'DateType',
    'DecimalType',
    'DoubleType',
    'FirebirdCharType',
    'FirebirdDecFloatType',
    'FirebirdInt128Type',
    'FirebirdTimeStampTzType',
    'FirebirdTimeTzType',
    'FirebirdTimeWithoutTimeZoneType',
    'FirebirdVarCharType',
    'FloatType',
    'IntegerType',
    'PRECISION_PARAMETERS',
    'SmallIntType',
    'Spelling',
    'TextType',
    'TimeType',
    'TimeTzType',
    'TimestampType',
    'TimestampTzType',
    'VarBinaryType',
    'VarCharType',
    'is_declaration_text',
    'is_qualified_identifier',
    'parse_spelling',
]


def __getattr__(name):
    """Resolve a public name from this namespace lazily (no import cycles)."""
    module_name = _EXPORTS.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module = importlib.import_module(module_name)
    value = vars(module)[name]
    globals()[name] = value
    return value
