from xmltodict import parse, unparse
import pytest
import re
from textwrap import dedent
from collections import ChainMap, UserDict
from types import MappingProxyType

_HEADER_RE = re.compile(r'^[^\n]*\n')


def _strip(fullxml):
    return _HEADER_RE.sub('', fullxml)


def test_root():
    obj = {'a': None}
    assert obj == parse(unparse(obj))
    assert unparse(obj) == unparse(parse(unparse(obj)))


def test_simple_cdata():
    obj = {'a': 'b'}
    assert obj == parse(unparse(obj))
    assert unparse(obj) == unparse(parse(unparse(obj)))


def test_cdata():
    obj = {'a': {'#text': 'y'}}
    assert obj == parse(unparse(obj), force_cdata=True)
    assert unparse(obj) == unparse(parse(unparse(obj)))


def test_attrib():
    obj = {'a': {'@href': 'x'}}
    assert obj == parse(unparse(obj))
    assert unparse(obj) == unparse(parse(unparse(obj)))


@pytest.mark.parametrize('cdata_key', ['#text', '_text'])
def test_force_list_text_roundtrip(cdata_key):
    xml = '<item id="1">Tea &amp; coffee</item>'
    obj = parse(xml, force_list=True, cdata_key=cdata_key)
    assert obj == {'item': [{'@id': '1', cdata_key: ['Tea & coffee']}]}
    assert unparse(obj, cdata_key=cdata_key, full_document=False) == xml


def test_force_list_text_is_validated():
    with pytest.raises(ValueError, match='Invalid text value'):
        unparse({'item': {'#text': ['bad\x00text']}})


def test_attrib_and_cdata():
    obj = {'a': {'@href': 'x', '#text': 'y'}}
    assert obj == parse(unparse(obj))
    assert unparse(obj) == unparse(parse(unparse(obj)))


def test_list():
    obj = {'a': {'b': ['1', '2', '3']}}
    assert obj == parse(unparse(obj))
    assert unparse(obj) == unparse(parse(unparse(obj)))


def test_list_expand_iter():
    obj = {'a': {'b': [['1', '2'], ['3',]]}}
    #assert obj == parse(unparse(obj, expand_iter="item")))
    exp_xml = dedent('''\
    <?xml version="1.0" encoding="utf-8"?>
    <a><b><item>1</item><item>2</item></b><b><item>3</item></b></a>''')
    assert exp_xml == unparse(obj, expand_iter="item")


def test_generator():
    obj = {'a': {'b': ['1', '2', '3']}}

    def lazy_obj():
        return {'a': {'b': (i for i in ('1', '2', '3'))}}
    assert obj == parse(unparse(lazy_obj()))
    assert unparse(lazy_obj()) == unparse(parse(unparse(lazy_obj())))


def test_no_root():
    with pytest.raises(ValueError):
        unparse({})


def test_multiple_roots():
    with pytest.raises(ValueError):
        unparse({'a': '1', 'b': '2'})
    with pytest.raises(ValueError):
        unparse({'a': ['1', '2', '3']})


def test_no_root_nofulldoc():
    assert unparse({}, full_document=False) == ''


def test_multiple_roots_nofulldoc():
    obj = {"a": 1, "b": 2}
    xml = unparse(obj, full_document=False)
    assert xml == '<a>1</a><b>2</b>'
    obj = {'a': [1, 2]}
    xml = unparse(obj, full_document=False)
    assert xml == '<a>1</a><a>2</a>'


def test_nested():
    obj = {'a': {'b': '1', 'c': '2'}}
    assert obj == parse(unparse(obj))
    assert unparse(obj) == unparse(parse(unparse(obj)))
    obj = {'a': {'b': {'c': {'@a': 'x', '#text': 'y'}}}}
    assert obj == parse(unparse(obj))
    assert unparse(obj) == unparse(parse(unparse(obj)))


@pytest.mark.parametrize('mapping_type', [UserDict, ChainMap, MappingProxyType])
@pytest.mark.parametrize('expand_iter', [None, 'item'])
@pytest.mark.parametrize('short_empty_elements', [False, True])
def test_mapping_values(mapping_type, expand_iter, short_empty_elements):
    obj = {'root': mapping_type({
        '@id': 7,
        'child': [mapping_type({'@active': True, '#text': b'value'}),
                  mapping_type({})],
    })}
    xml = unparse(obj, expand_iter=expand_iter,
                  short_empty_elements=short_empty_elements)
    assert parse(xml) == {'root': {
        '@id': '7',
        'child': [{'@active': 'true', '#text': 'value'}, None],
    }}


@pytest.mark.parametrize('xml', [
    '<root><child>value</child></root>',
    '<root id="7"><child>one</child><child>two</child></root>',
    '<root><child active="true">value</child><empty/></root>',
])
def test_userdict_constructor_roundtrip(xml):
    obj = parse(xml, dict_constructor=UserDict)
    assert parse(unparse(obj)) == parse(xml)


def test_userdict_constructor_namespace_roundtrip():
    xml = '<root xmlns:n="urn:example"><n:child n:id="7">value</n:child></root>'
    obj = parse(xml, process_namespaces=True, dict_constructor=UserDict)
    result = unparse(obj, namespaces={'urn:example': 'n'})
    assert parse(result, process_namespaces=True) == parse(xml, process_namespaces=True)


@pytest.mark.parametrize('mapping_type', [UserDict, ChainMap, MappingProxyType])
def test_mapping_namespace_declarations(mapping_type):
    obj = {'root': {
        '@xmlns': mapping_type({'n': 'urn:example'}),
        'n:child': 'value',
    }}
    assert parse(unparse(obj), process_namespaces=True) == {
        'root': {'@xmlns': {'n': 'urn:example'},
                 'urn:example:child': 'value'},
    }


@pytest.mark.parametrize('mapping_type', [UserDict, ChainMap, MappingProxyType])
@pytest.mark.parametrize('key', ['bad>name', '@bad>name'])
def test_mapping_names_are_validated(mapping_type, key):
    with pytest.raises(ValueError, match='Invalid .* name'):
        unparse({'root': mapping_type({key: 'value'})})


def test_semistructured():
    xml = '<a>abc<d/>efg</a>'
    assert _strip(unparse(parse(xml))) == '<a><d></d>abcefg</a>'


def test_preprocessor():
    obj = {"a": {"b:int": [1, 2], "b": "c"}}

    def p(key, value):
        try:
            key, _ = key.split(':')
        except ValueError:
            pass
        return key, value

    assert _strip(unparse(obj, preprocessor=p)) == '<a><b>1</b><b>2</b><b>c</b></a>'


def test_preprocessor_skipkey():
    obj = {'a': {'b': 1, 'c': 2}}

    def p(key, value):
        if key == 'b':
            return None
        return key, value

    assert _strip(unparse(obj, preprocessor=p)) == '<a><c>2</c></a>'


def test_attr_order_roundtrip():
    xml = '<root a="1" b="2" c="3"></root>'
    assert xml == _strip(unparse(parse(xml)))


def test_pretty_print():
    obj = {
        "a": {
            "b": [{"c": [1, 2]}, 3],
            "x": "y",
        }
    }
    newl = '\n'
    indent = '....'
    xml = dedent('''\
    <?xml version="1.0" encoding="utf-8"?>
    <a>
    ....<b>
    ........<c>1</c>
    ........<c>2</c>
    ....</b>
    ....<b>3</b>
    ....<x>y</x>
    </a>''')
    assert xml == unparse(obj, pretty=True, newl=newl, indent=indent)


def test_unparse_with_element_comment():
    obj = {"a": {"#comment": "note", "b": "1"}}
    xml = _strip(unparse(obj, full_document=True))
    assert xml == "<a><!--note--><b>1</b></a>"


def test_unparse_with_multiple_element_comments():
    obj = {"a": {"#comment": ["n1", "n2"], "b": "1"}}
    xml = _strip(unparse(obj, full_document=True))
    assert xml == "<a><!--n1--><!--n2--><b>1</b></a>"


def test_unparse_with_top_level_comment():
    obj = {"#comment": "top", "a": "1"}
    xml = _strip(unparse(obj, full_document=True))
    assert xml == "<!--top--><a>1</a>"


def test_unparse_with_multiple_top_level_comments():
    obj = {"#comment": ["t1", "t2"], "a": "1"}
    xml = _strip(unparse(obj, full_document=True))
    assert xml == "<!--t1--><!--t2--><a>1</a>"


def test_unparse_with_bytes_comment_uses_output_encoding():
    obj = {"#comment": b"caf\xe9", "a": "1"}
    xml = _strip(unparse(obj, full_document=True, encoding="iso-8859-1"))
    assert xml == "<!--caf\xe9--><a>1</a>"


@pytest.mark.parametrize("full_document", [True, False])
def test_unparse_rejects_comment_unencodable_in_binary_output(full_document):
    from io import BytesIO

    obj = {"a": {"#comment": "café", "b": "café"}}
    with pytest.raises(UnicodeEncodeError):
        unparse(obj, output=BytesIO(), encoding="ascii",
                full_document=full_document)


@pytest.mark.parametrize("output", [None, "text"])
@pytest.mark.parametrize("full_document", [True, False])
def test_unparse_preserves_unicode_comment_in_text_output(output, full_document):
    from io import StringIO

    obj = {"a": {"#comment": "café", "b": "café"}}
    target = StringIO() if output == "text" else None
    result = unparse(obj, output=target, encoding="ascii",
                     full_document=full_document)
    if target is not None:
        result = target.getvalue()
    assert parse(result, process_comments=True) == obj


def test_unparse_respects_caller_text_writer_encoding():
    from io import BytesIO, TextIOWrapper

    obj = {"a": {"#comment": "café", "b": "café"}}
    target = BytesIO()
    writer = TextIOWrapper(target, encoding="utf-8", write_through=True)
    unparse(obj, output=writer, encoding="ascii", full_document=False)
    assert parse(target.getvalue(), process_comments=True) == obj


@pytest.mark.parametrize("encoding", ["utf-8", "iso-8859-1", "utf-16"])
def test_unparse_preserves_encodable_comment_in_binary_output(encoding):
    from io import BytesIO

    obj = {"a": {"#comment": "café", "b": "café"}}
    target = BytesIO()
    unparse(obj, output=target, encoding=encoding)
    assert parse(target.getvalue(), process_comments=True) == obj


@pytest.mark.parametrize("encoding", [None, "locale"])
@pytest.mark.parametrize("comment", ["note", "café", "日本語", "😀"])
def test_unparse_uses_resolved_binary_output_encoding(encoding, comment):
    from io import BytesIO, TextIOWrapper

    with TextIOWrapper(BytesIO(), encoding=encoding) as writer:
        resolved_encoding = writer.encoding

    obj = {"a": {"#comment": comment}}
    target = BytesIO()
    try:
        comment.encode(resolved_encoding)
    except UnicodeEncodeError:
        with pytest.raises(UnicodeEncodeError):
            unparse(obj, output=target, encoding=encoding, full_document=False)
    else:
        unparse(obj, output=target, encoding=encoding, full_document=False)
        assert parse(target.getvalue().decode(resolved_encoding),
                     process_comments=True) == obj


def test_unparse_can_escape_unencodable_regular_text():
    from io import BytesIO

    obj = {"a": {"#comment": "note", "b": "café"}}
    target = BytesIO()
    unparse(obj, output=target, encoding="ascii")
    assert parse(target.getvalue(), process_comments=True) == obj


def test_unparse_invalid_bytes_comment_replaced_by_default():
    obj = {"#comment": b"\xff", "a": "1"}
    xml = _strip(unparse(obj, full_document=True, encoding="utf-8"))
    assert xml == "<!--\ufffd--><a>1</a>"


def test_unparse_rejects_invalid_bytes_comment_for_encoding_with_strict():
    obj = {"#comment": b"\xff", "a": "1"}
    with pytest.raises(UnicodeDecodeError, match="'utf-8' codec can't decode byte 0xff"):
        unparse(
            obj,
            full_document=True,
            encoding="utf-8",
            bytes_errors="strict",
        )


def test_unparse_rejects_comment_with_double_hyphen():
    obj = {"#comment": "bad--comment", "a": "1"}
    with pytest.raises(ValueError, match="cannot contain '--'"):
        unparse(obj, full_document=True)


def test_unparse_rejects_comment_ending_with_hyphen():
    obj = {"#comment": "trailing-", "a": "1"}
    with pytest.raises(ValueError, match="cannot end with '-'"):
        unparse(obj, full_document=True)


def test_unparse_rejects_control_chars_in_text():
    for bad in ("x\x08y", "x\x00y", "x\x1by", "\ufffe"):
        with pytest.raises(ValueError, match="text value"):
            unparse({"a": bad}, full_document=False)


@pytest.mark.parametrize('bad', ['x\x08y', 'x\x00y', 'x\x1by', '\ufffe',
                                 '\ud800'])
def test_unparse_rejects_control_chars_in_comment(bad):
    with pytest.raises(ValueError, match="comment value"):
        unparse({"a": {"#comment": bad}}, full_document=False)


def test_unparse_rejects_control_chars_in_attribute():
    with pytest.raises(ValueError, match="attribute value"):
        unparse({"a": {"@k": "v\x01"}}, full_document=False)


@pytest.mark.parametrize('prefix', ['', 'p'])
def test_namespace_declaration_rejects_invalid_attribute_value(prefix):
    with pytest.raises(ValueError, match='attribute value'):
        unparse({'root': {'@xmlns': {prefix: b'urn:bad\x01'}}})


@pytest.mark.parametrize('suffix', ['plain', '\tend', '\rend', '🌍'])
def test_long_xml_values_roundtrip(suffix):
    value = 'a' * 8192 + suffix
    obj = {'root': {'@attr': value, '#text': value}}
    assert parse(unparse(obj), strip_whitespace=False) == obj


@pytest.mark.parametrize('suffix', ['\x01', '\udfff', '\ufffe'])
def test_long_text_rejects_invalid_trailing_character(suffix):
    with pytest.raises(ValueError, match='text value'):
        unparse({'root': 'a' * 8192 + suffix})


def test_unparse_allows_valid_whitespace_in_text():
    obj = {"a": "line1\nline2\tend"}
    out = unparse(obj, full_document=False)
    assert parse(out) == obj



def test_pretty_print_with_int_indent():
    obj = {
        "a": {
            "b": [{"c": [1, 2]}, 3],
            "x": "y",
        }
    }
    newl = '\n'
    indent = 2
    xml = dedent('''\
    <?xml version="1.0" encoding="utf-8"?>
    <a>
      <b>
        <c>1</c>
        <c>2</c>
      </b>
      <b>3</b>
      <x>y</x>
    </a>''')
    assert xml == unparse(obj, pretty=True, newl=newl, indent=indent)


def test_comment_roundtrip_limited():
    # Input with top-level comments and an element-level comment
    xml = """
    <!--top1--><a><b>1</b><!--e1--></a><!--top2-->
    """
    # Parse with comment processing enabled
    parsed1 = parse(xml, process_comments=True)
    # Unparse and parse again (roundtrip)
    xml2 = unparse(parsed1)
    parsed2 = parse(xml2, process_comments=True)

    # Content preserved
    assert 'a' in parsed2
    assert parsed2['a']['b'] == '1'

    # Element-level comment preserved under '#comment'
    assert parsed2['a']['#comment'] == 'e1'

    # Top-level comments preserved as a list (order not guaranteed)
    top = parsed2.get('#comment')
    assert top is not None
    top_list = top if isinstance(top, list) else [top]
    assert set(top_list) == {'top1', 'top2'}


def test_encoding():
    value = chr(39321)
    obj = {'a': value}
    utf8doc = unparse(obj, encoding='utf-8')
    latin1doc = unparse(obj, encoding='iso-8859-1')
    assert parse(utf8doc) == parse(latin1doc)
    assert parse(utf8doc) == obj


def test_fulldoc():
    xml_declaration_re = re.compile(
        '^' + re.escape('<?xml version="1.0" encoding="utf-8"?>'))
    assert xml_declaration_re.match(unparse({'a': 1}))
    assert not xml_declaration_re.match(unparse({'a': 1}, full_document=False))


def test_non_string_value():
    obj = {'a': 1}
    assert '<a>1</a>' == _strip(unparse(obj))


def test_non_string_attr():
    obj = {'a': {'@attr': 1}}
    assert '<a attr="1"></a>' == _strip(unparse(obj))


def test_short_empty_elements():
    obj = {'a': None}
    assert '<a/>' == _strip(unparse(obj, short_empty_elements=True))


def test_namespace_support():
    obj = {
        "http://defaultns.com/:root": {
            "@xmlns": {
                "": "http://defaultns.com/",
                "a": "http://a.com/",
                "b": "http://b.com/",
            },
            "http://defaultns.com/:x": {
                "@http://a.com/:attr": "val",
                "#text": "1",
            },
            "http://a.com/:y": "2",
            "http://b.com/:z": "3",
        },
    }
    ns = {
        'http://defaultns.com/': '',
        'http://a.com/': 'a',
        'http://b.com/': 'b',
    }

    expected_xml = '''<?xml version="1.0" encoding="utf-8"?>
<root xmlns="http://defaultns.com/" xmlns:a="http://a.com/" \
xmlns:b="http://b.com/"><x a:attr="val">1</x><a:y>2</a:y><b:z>3</b:z></root>'''
    xml = unparse(obj, namespaces=ns)

    assert xml == expected_xml


def test_namespaced_attribute_with_empty_prefix_keeps_local_name():
    # Mapping an attribute namespace to the empty prefix strips the namespace;
    # default namespaces do not apply to attributes. The local attribute name
    # must still be emitted intact, without dropping its first character.
    obj = {
        'root': {
            '@xmlns': {'': 'urn:d'},
            '@urn:d:myattr': 'val',
            '#text': 'x',
        },
    }
    xml = unparse(obj, namespaces={'urn:d': ''}, full_document=False)
    assert xml == '<root xmlns="urn:d" myattr="val">x</root>'


def test_unmapped_namespaced_attribute_keeps_local_name():
    # An unmapped attribute namespace is stripped, not moved into a default
    # namespace; the local attribute name must still be preserved.
    obj = {'root': {'@urn:d:myattr': 'val', '#text': 'x'}}
    xml = unparse(obj, namespaces={'urn:other': 'o'}, full_document=False)
    assert xml == '<root myattr="val">x</root>'


def test_custom_namespace_separator_emits_colon_qualified_names():
    # namespace_separator only splits the dict keys; the XML output must
    # still join prefix and local name with ":".
    obj = {
        'urn:d|root': {
            '@xmlns': {'d': 'urn:d'},
            '@urn:d|attr': 'val',
            'urn:d|child': 'x',
        },
    }
    xml = unparse(obj, namespaces={'urn:d': 'd'}, namespace_separator='|',
                  full_document=False)
    assert xml == ('<d:root xmlns:d="urn:d" d:attr="val">'
                   '<d:child>x</d:child></d:root>')
    assert parse(xml, process_namespaces=True, namespace_separator='|') == obj


@pytest.mark.parametrize('obj', [
    {'urn:books_title': 'A'},
    {'root': {'child': {'@urn:books_id': '42'}}},
    {'root': {'item': [{'@xmlns': {'b': 'urn:books'}}, {'urn:books_title': 'A'}]}},
])
def test_full_document_rejects_undeclared_namespace_prefix(obj):
    with pytest.raises(ValueError, match="Undeclared namespace prefix 'b'"):
        unparse(obj, namespaces={'urn:books': 'b'}, namespace_separator='_')


@pytest.mark.parametrize('separator', ['_', ':'])
def test_full_document_inherits_explicit_namespace_declarations(separator):
    key = 'urn:books' + separator + 'title'
    xml_uri = 'http://www.w3.org/XML/1998/namespace'
    obj = {'root': {'@xmlns:b': 'urn:books', key: {'@xml:lang': 'en'}}}
    xml = unparse(obj, namespaces={'urn:books': 'b'},
                  namespace_separator=separator)
    assert '<b:title' in xml
    assert parse(xml, process_namespaces=True)['root']['urn:books:title'] == {
        '@' + xml_uri + ':lang': 'en',
    }


def test_full_document_rejects_empty_prefixed_namespace_declaration():
    obj = {'urn:books_title': {'@xmlns': {'b': ''}}}
    with pytest.raises(ValueError, match="Empty namespace URI for prefix 'b'"):
        unparse(obj, namespaces={'urn:books': 'b'}, namespace_separator='_')


def test_fragment_can_use_a_namespace_declared_by_its_parent():
    xml = unparse({'root': {'urn:books_title': 'A'}}, full_document=False,
                  namespaces={'urn:books': 'b'}, namespace_separator='_')
    assert xml == '<root><b:title>A</b:title></root>'


@pytest.mark.parametrize('namespaces', [{'urn:d': ''}, {'urn:other': 'p'}])
def test_collapsed_attribute_local_name_can_start_with_attr_prefix(namespaces):
    obj = {'root': {'attr_urn:d:attr_code': '42'}}
    xml = unparse(obj, attr_prefix='attr_', namespaces=namespaces,
                  full_document=False)
    assert xml == '<root attr_code="42"></root>'


def test_namespaced_attribute_with_custom_attr_prefix_keeps_local_name():
    obj = {'root': {'!urn:d:myattr': 'val', '#text': 'x'}}
    xml = unparse(
        obj, namespaces={'urn:d': ''}, attr_prefix='!', full_document=False
    )
    assert xml == '<root myattr="val">x</root>'


def test_xmlns_values_use_consistent_boolean_coercion():
    xml = unparse({"root": {"@xmlns": {"a": True}}}, full_document=False)
    assert xml == '<root xmlns:a="true"></root>'


def test_xmlns_dict_honors_custom_attr_prefix():
    # A namespace-declaration dict must be recognized under a custom
    # attr_prefix, like every other attribute — otherwise unparse cannot
    # round-trip what parse(..., attr_prefix="!") produced.
    xml = unparse(
        {"root": {"!xmlns": {"a": "http://a.com/"}, "!id": "7"}},
        attr_prefix="!",
        full_document=False,
    )
    assert xml == '<root xmlns:a="http://a.com/" id="7"></root>'


def test_namespace_roundtrip_honors_custom_attr_prefix():
    obj = parse(
        '<root xmlns:a="http://a.com/" id="7"><a:y>2</a:y></root>',
        process_namespaces=True,
        attr_prefix="!",
    )

    xml = unparse(
        obj,
        attr_prefix="!",
        namespaces={"http://a.com/": "a"},
        full_document=False,
    )

    assert xml == '<root id="7" xmlns:a="http://a.com/"><a:y>2</a:y></root>'


@pytest.mark.parametrize('attr_prefix, namespace', [
    ('@', 'urn:example@'),
    ('@@', 'urn:example@@'),
    ('_', 'urn:example_'),
    ('attr_', 'urn:test'),
    ('http', 'http://example.com/http'),
    ('urn', 'urn:example'),
    ('u_', 'urn:example'),
    ('@', 'http://example.com/'),
])
@pytest.mark.parametrize('short_empty_elements', [False, True])
def test_namespace_uri_preserved_with_attr_prefix(
        attr_prefix, namespace, short_empty_elements):
    original = (
        '<p:root xmlns:p="{}" p:code="x">'
        '<child id="y"/></p:root>'
    ).format(namespace)
    options = dict(process_namespaces=True, attr_prefix=attr_prefix)
    obj = parse(original, **options)

    xml = unparse(obj, attr_prefix=attr_prefix, namespaces={namespace: 'p'},
                  short_empty_elements=short_empty_elements)

    assert parse(xml, **options) == obj
    assert '<p:root p:code="x"' in xml


@pytest.mark.parametrize('attr_prefix, namespace', [
    ('@', 'urn:example@'),
    ('@@', 'urn:example@@'),
    ('_', 'urn:example_'),
    ('attr_', 'urn:test'),
    ('u_', 'urn:example'),
    ('@', 'http://example.com/'),
])
def test_nested_namespace_uri_preserved_with_attr_prefix(attr_prefix, namespace):
    original = (
        '<root xmlns:p="{}"><p:child p:code="x"/></root>'
    ).format(namespace)
    options = dict(process_namespaces=True, attr_prefix=attr_prefix)
    obj = parse(original, **options)

    xml = unparse(obj, attr_prefix=attr_prefix, namespaces={namespace: 'p'})

    assert parse(xml, **options) == obj
    assert '<p:child p:code="x"' in xml


def test_xmlns_values_decode_bytes_with_output_encoding():
    xml = unparse(
        {"root": {"@xmlns": {"a": b"http://ex\xe9.com/"}}},
        full_document=False,
        encoding="iso-8859-1",
    )
    assert xml == '<root xmlns:a="http://ex\xe9.com/"></root>'


def test_xmlns_values_replace_invalid_bytes_by_default():
    xml = unparse(
        {"root": {"@xmlns": {"a": b"\xff"}}},
        full_document=False,
        encoding="utf-8",
    )
    assert xml == '<root xmlns:a="\ufffd"></root>'


def test_xmlns_values_reject_invalid_bytes_with_strict():
    with pytest.raises(UnicodeDecodeError, match="'utf-8' codec can't decode byte 0xff"):
        unparse(
            {"root": {"@xmlns": {"a": b"\xff"}}},
            full_document=False,
            encoding="utf-8",
            bytes_errors="strict",
        )


def test_boolean_unparse():
    expected_xml = '<?xml version="1.0" encoding="utf-8"?>\n<x>true</x>'
    xml = unparse(dict(x=True))
    assert xml == expected_xml

    expected_xml = '<?xml version="1.0" encoding="utf-8"?>\n<x>false</x>'
    xml = unparse(dict(x=False))
    assert xml == expected_xml

    expected_xml = '<?xml version="1.0" encoding="utf-8"?>\n<x attr="true"></x>'
    xml = unparse({'x': {'@attr': True}})
    assert xml == expected_xml

    expected_xml = '<?xml version="1.0" encoding="utf-8"?>\n<x attr="false"></x>'
    xml = unparse({'x': {'@attr': False}})
    assert xml == expected_xml


def test_unparse_bytes_in_attributes_and_cdata_use_output_encoding():
    xml = unparse({"x": {"@attr": b"caf\xe9", "#text": b"caf\xe9"}}, full_document=False, encoding="iso-8859-1")
    assert xml == '<x attr="caf\xe9">caf\xe9</x>'


def test_unparse_bytes_text_node_uses_output_encoding():
    xml = unparse({"x": b"caf\xe9"}, full_document=False, encoding="iso-8859-1")
    assert xml == "<x>caf\xe9</x>"


def test_unparse_bytes_text_node_with_expand_iter_uses_output_encoding():
    xml = unparse({"x": b"caf\xe9"}, full_document=False, encoding="iso-8859-1", expand_iter="item")
    assert xml == "<x>caf\xe9</x>"


def test_unparse_invalid_bytes_in_attributes_and_cdata_replaced_by_default():
    xml = unparse({"x": {"@attr": b"\xff", "#text": b"\xff"}}, full_document=False, encoding="utf-8")
    assert xml == '<x attr="\ufffd">\ufffd</x>'


def test_unparse_invalid_bytes_text_node_replaced_by_default():
    xml = unparse({"x": b"\xff"}, full_document=False, encoding="utf-8")
    assert xml == "<x>\ufffd</x>"


def test_unparse_rejects_invalid_bytes_in_attributes_and_cdata_for_encoding_with_strict():
    with pytest.raises(UnicodeDecodeError, match="'utf-8' codec can't decode byte 0xff"):
        unparse({"x": {"@attr": b"\xff"}}, full_document=False, encoding="utf-8", bytes_errors="strict")
    with pytest.raises(UnicodeDecodeError, match="'utf-8' codec can't decode byte 0xff"):
        unparse({"x": {"#text": b"\xff"}}, full_document=False, encoding="utf-8", bytes_errors="strict")


def test_unparse_rejects_invalid_bytes_text_node_for_encoding_with_strict():
    with pytest.raises(UnicodeDecodeError, match="'utf-8' codec can't decode byte 0xff"):
        unparse({"x": b"\xff"}, full_document=False, encoding="utf-8", bytes_errors="strict")


def test_unparse_rejects_invalid_bytes_errors_handler():
    with pytest.raises(ValueError, match="Invalid bytes_errors handler: nope"):
        unparse({"x": {"@attr": b"\xff"}}, full_document=False, bytes_errors="nope")


def test_rejects_tag_name_with_angle_brackets():
    # Minimal guard: disallow '<' or '>' to prevent breaking tag context
    with pytest.raises(ValueError):
        unparse({"m><tag>content</tag": "unsafe"}, full_document=False)


def test_rejects_attribute_name_with_angle_brackets():
    # Now we expect bad attribute names to be rejected
    with pytest.raises(ValueError):
        unparse(
            {"a": {"@m><tag>content</tag": "unsafe", "#text": "x"}},
            full_document=False,
        )


def test_rejects_malicious_xmlns_prefix():
    # xmlns prefixes go under @xmlns mapping; reject angle brackets in prefix
    with pytest.raises(ValueError):
        unparse(
            {
                "a": {
                    "@xmlns": {"m><bad": "http://example.com/"},
                    "#text": "x",
                }
            },
            full_document=False,
        )


def test_attribute_values_with_angle_brackets_are_escaped():
    # Attribute values should be escaped by XMLGenerator
    xml = unparse({"a": {"@attr": "1<middle>2", "#text": "x"}}, full_document=False)
    # The generated XML should contain escaped '<' and '>' within the attribute value
    assert 'attr="1&lt;middle&gt;2"' in xml


def test_rejects_tag_name_starting_with_question():
    with pytest.raises(ValueError):
        unparse({"?pi": "data"}, full_document=False)


def test_rejects_tag_name_starting_with_bang():
    with pytest.raises(ValueError):
        unparse({"!decl": "data"}, full_document=False)


def test_rejects_attribute_name_starting_with_question():
    with pytest.raises(ValueError):
        unparse({"a": {"@?weird": "x"}}, full_document=False)


def test_rejects_attribute_name_starting_with_bang():
    with pytest.raises(ValueError):
        unparse({"a": {"@!weird": "x"}}, full_document=False)


def test_rejects_xmlns_prefix_starting_with_question_or_bang():
    with pytest.raises(ValueError):
        unparse({"a": {"@xmlns": {"?p": "http://e/"}}}, full_document=False)
    with pytest.raises(ValueError):
        unparse({"a": {"@xmlns": {"!p": "http://e/"}}}, full_document=False)


def test_rejects_non_string_names():
    class Weird:
        def __str__(self):
            return "bad>name"

    # Non-string element key
    with pytest.raises(ValueError):
        unparse({Weird(): "x"}, full_document=False)
    # Non-string attribute key
    with pytest.raises(ValueError):
        unparse({"a": {Weird(): "x"}}, full_document=False)


def test_rejects_tag_name_with_slash():
    with pytest.raises(ValueError):
        unparse({"bad/name": "x"}, full_document=False)


def test_rejects_tag_name_with_whitespace():
    for name in ["bad name", "bad\tname", "bad\nname"]:
        with pytest.raises(ValueError):
            unparse({name: "x"}, full_document=False)


def test_rejects_attribute_name_with_slash():
    with pytest.raises(ValueError):
        unparse({"a": {"@bad/name": "x"}}, full_document=False)


def test_rejects_attribute_name_with_whitespace():
    for name in ["@bad name", "@bad\tname", "@bad\nname"]:
        with pytest.raises(ValueError):
            unparse({"a": {name: "x"}}, full_document=False)


def test_rejects_xmlns_prefix_with_slash_or_whitespace():
    # Slash
    with pytest.raises(ValueError):
        unparse({"a": {"@xmlns": {"bad/prefix": "http://e/"}}}, full_document=False)
    # Whitespace
    with pytest.raises(ValueError):
        unparse({"a": {"@xmlns": {"bad prefix": "http://e/"}}}, full_document=False)


def test_rejects_names_with_quotes_and_equals():
    # Element names
    for name in ['a"b', "a'b", "a=b"]:
        with pytest.raises(ValueError):
            unparse({name: "x"}, full_document=False)
    # Attribute names
    for name in ['@a"b', "@a'b", "@a=b"]:
        with pytest.raises(ValueError):
            unparse({"a": {name: "x"}}, full_document=False)
    # xmlns prefixes
    for prefix in ['a"b', "a'b", "a=b"]:
        with pytest.raises(ValueError):
            unparse({"a": {"@xmlns": {prefix: "http://e/"}}}, full_document=False)


def test_pretty_print_and_short_empty_elements_consistency():
    """Test that pretty and compact modes produce equivalent results when stripped.

    This test covers issue #352: Edge case with pretty_print and short_empty_elements.
    When short_empty_elements=True, empty elements should be written as <tag/>
    regardless of whether pretty printing is enabled.
    """
    # Test case from issue #352: empty list child
    input_dict = {"Foos": {"Foo": []}}

    compact = unparse(
        input_dict, pretty=False, short_empty_elements=True, full_document=False
    )
    pretty = unparse(
        input_dict, pretty=True, short_empty_elements=True, full_document=False
    )
    pretty_compacted = pretty.replace("\n", "").replace("\t", "")

    # They should be equal when pretty formatting is stripped
    assert pretty_compacted == compact
    assert compact == "<Foos/>"
    assert pretty_compacted == "<Foos/>"


def test_empty_list_filtering():
    """Test that empty lists are filtered out and don't create empty child elements."""
    # Test various cases with empty lists
    test_cases = [
        # Case 1: Single empty list child
        ({"Foos": {"Foo": []}}, "<Foos/>"),
        # Case 2: Multiple empty list children
        ({"Foos": {"Foo": [], "Bar": []}}, "<Foos/>"),
        # Case 3: Mixed empty and non-empty children
        ({"Foos": {"Foo": [], "Bar": "value"}}, "<Foos><Bar>value</Bar></Foos>"),
        # Case 4: Nested empty lists
        ({"Foos": {"Foo": {"Bar": []}}}, "<Foos><Foo/></Foos>"),
        # Case 5: Empty list with attributes
        ({"Foos": {"@attr": "value", "Foo": []}}, '<Foos attr="value"/>'),
    ]

    for input_dict, expected_compact in test_cases:
        # Test compact mode
        compact = unparse(
            input_dict,
            pretty=False,
            short_empty_elements=True,
            full_document=False,
        )
        assert compact == expected_compact

        # Test pretty mode
        pretty = unparse(
            input_dict,
            pretty=True,
            short_empty_elements=True,
            full_document=False,
        )
        pretty_compacted = pretty.replace("\n", "").replace("\t", "")
        assert pretty_compacted == expected_compact


def test_empty_list_filtering_with_short_empty_elements_false():
    """Test that empty lists are still filtered when short_empty_elements=False."""
    input_dict = {"Foos": {"Foo": []}}

    # With short_empty_elements=False, empty elements should be <tag></tag>
    compact = unparse(
        input_dict, pretty=False, short_empty_elements=False, full_document=False
    )
    pretty = unparse(
        input_dict, pretty=True, short_empty_elements=False, full_document=False
    )
    pretty_compacted = pretty.replace("\n", "").replace("\t", "")

    # They should be equal when pretty formatting is stripped
    assert pretty_compacted == compact
    assert compact == "<Foos></Foos>"
    assert pretty_compacted == "<Foos></Foos>"


def test_non_empty_lists_are_not_filtered():
    """Test that non-empty lists are not filtered out."""
    # Test with non-empty lists
    input_dict = {"Foos": {"Foo": ["item1", "item2"]}}

    compact = unparse(
        input_dict, pretty=False, short_empty_elements=True, full_document=False
    )
    pretty = unparse(
        input_dict, pretty=True, short_empty_elements=True, full_document=False
    )
    pretty_compacted = pretty.replace("\n", "").replace("\t", "")

    # The lists should be processed normally
    assert pretty_compacted == compact
    assert compact == "<Foos><Foo>item1</Foo><Foo>item2</Foo></Foos>"
    assert (
        pretty_compacted == "<Foos><Foo>item1</Foo><Foo>item2</Foo></Foos>"
    )


def test_empty_dict_vs_empty_list_behavior():
    """Test the difference between empty dicts and empty lists."""
    # Empty dict should create a child element
    input_dict_dict = {"Foos": {"Foo": {}}}
    compact_dict = unparse(
        input_dict_dict,
        pretty=False,
        short_empty_elements=True,
        full_document=False,
    )
    assert compact_dict == "<Foos><Foo/></Foos>"

    # Empty list should be filtered out
    input_dict_list = {"Foos": {"Foo": []}}
    compact_list = unparse(
        input_dict_list,
        pretty=False,
        short_empty_elements=True,
        full_document=False,
    )
    assert compact_list == "<Foos/>"

    # They should be different
    assert compact_dict != compact_list


def test_non_string_text_with_attributes():
    """Test that non-string #text values work when tag has attributes.

    This test covers GitHub issue #366: Tag value (#text) must be a string
    when tag has additional parameters - unparse.

    Also tests that plain values and explicit #text values are treated
    consistently (both go through the same conversion logic).
    """
    # Test cases for explicit #text values with attributes
    assert unparse({"a": {"@param": "test", "#text": 1}}, full_document=False) == '<a param="test">1</a>'

    assert unparse({"a": {"@param": 42, "#text": 3.14}}, full_document=False) == '<a param="42">3.14</a>'

    assert unparse({"a": {"@param": "flag", "#text": True}}, full_document=False) == '<a param="flag">true</a>'

    assert unparse({"a": {"@param": "test", "#text": None}}, full_document=False) == '<a param="test"></a>'

    assert unparse({"a": {"@param": "test", "#text": "string"}}, full_document=False) == '<a param="test">string</a>'

    assert unparse({"a": {"@attr1": "value1", "@attr2": 2, "#text": 100}}, full_document=False) == '<a attr1="value1" attr2="2">100</a>'

    # Test cases for plain values (should be treated the same as #text)
    assert unparse({"a": 1}, full_document=False) == '<a>1</a>'
    assert unparse({"a": 3.14}, full_document=False) == '<a>3.14</a>'
    assert unparse({"a": True}, full_document=False) == '<a>true</a>'
    assert unparse({"a": "hello"}, full_document=False) == '<a>hello</a>'
    assert unparse({"a": None}, full_document=False) == '<a></a>'

    # Consistency tests: plain values should match explicit #text values
    assert unparse({"a": 42}, full_document=False) == unparse({"a": {"#text": 42}}, full_document=False)

    assert unparse({"a": 3.14}, full_document=False) == unparse({"a": {"#text": 3.14}}, full_document=False)

    assert unparse({"a": True}, full_document=False) == unparse({"a": {"#text": True}}, full_document=False)

    assert unparse({"a": "hello"}, full_document=False) == unparse({"a": {"#text": "hello"}}, full_document=False)
    assert unparse({"a": None}, full_document=False) == unparse({"a": {"#text": None}}, full_document=False)


def test_none_text_with_short_empty_elements_and_attributes():
    obj = {"x": {"#text": None, "@pro": None}, "y": None}
    assert unparse(obj, short_empty_elements=True, full_document=False) == '<x pro=""/><y/>'


def test_none_attribute_serializes_as_empty_string():
    assert unparse({"x": {"@pro": None}}, full_document=False) == '<x pro=""></x>'


def test_unparse_skips_none_comment():
    obj = {"a": {"#comment": None, "b": "1"}}
    xml = _strip(unparse(obj, full_document=True))
    assert xml == "<a><b>1</b></a>"


def test_unparse_skips_empty_comment():
    obj = {"a": {"#comment": "", "b": "1"}}
    xml = _strip(unparse(obj, full_document=True))
    assert xml == "<a><b>1</b></a>"


def test_unparse_filters_none_and_empty_comments_in_list():
    obj = {"a": {"#comment": ["n1", None, "", "n2"], "b": "1"}}
    xml = _strip(unparse(obj, full_document=True))
    assert xml == "<a><!--n1--><!--n2--><b>1</b></a>"


def test_pretty_print_element_comments():
    obj = {"a": {"#comment": ["n1", "n2"], "b": "1"}}
    xml = dedent('''\
    <?xml version="1.0" encoding="utf-8"?>
    <a>
    \t<!--n1-->
    \t<!--n2-->
    \t<b>1</b>
    </a>''')
    assert xml == unparse(obj, pretty=True)


def test_pretty_print_top_level_comment_with_int_indent():
    obj = {"#comment": "top", "a": "1"}
    xml = dedent('''\
    <?xml version="1.0" encoding="utf-8"?>
    <!--top-->
    <a>1</a>''')
    assert xml == unparse(obj, pretty=True, indent=4)


def test_unparse_comment_does_not_escape_special_chars():
    """Comments must not have their content XML-escaped; & and < are literal in comments."""
    obj = {"a": {"#comment": "a & b < c > d", "b": "1"}}
    result = unparse(obj)
    assert "<!--a & b < c > d-->" in result
    # Verify round-trip preserves all special chars including quotes
    parsed = parse(result, process_comments=True)
    assert parsed["a"]["#comment"] == "a & b < c > d"

    # Also test quotes and > in comments
    obj2 = {"a": {"#comment": 'say "hello" & \'bye\'', "b": "1"}}
    result2 = unparse(obj2)
    assert "<!--say \"hello\" & 'bye'-->" in result2
    parsed2 = parse(result2, process_comments=True)
    assert parsed2["a"]["#comment"] == 'say "hello" & \'bye\''


@pytest.mark.parametrize('text', [
    'before\rafter', 'before\r\nafter', '\r', '\r\r\n',
    '&\r<\r>\r&#13;', 'before\nafter', 'before\tafter',
])
@pytest.mark.parametrize('short_empty_elements', [False, True])
def test_carriage_returns_in_text_roundtrip(text, short_empty_elements):
    obj = {'root': text}
    xml = unparse(obj, short_empty_elements=short_empty_elements)

    assert parse(xml, strip_whitespace=False) == obj
    assert '\r' not in xml


@pytest.mark.parametrize('value', [
    'before\r\nafter', b'before\r\nafter',
    bytearray(b'before\r\nafter'), memoryview(b'before\r\nafter'),
])
def test_carriage_returns_in_custom_cdata_roundtrip(value):
    obj = {'root': {'@attr': 'x\ry', '_text': value}}
    xml = unparse(obj, cdata_key='_text', short_empty_elements=True)

    assert parse(xml, cdata_key='_text', strip_whitespace=False) == {
        'root': {'@attr': 'x\ry', '_text': 'before\r\nafter'},
    }


@pytest.mark.parametrize('encoding', ['utf-8', 'utf-16'])
def test_carriage_returns_in_stream_output(encoding):
    from io import BytesIO

    obj = {'root': 'before\r\nafter'}
    output = BytesIO()
    assert unparse(obj, output=output, encoding=encoding) is None
    assert parse(output.getvalue(), strip_whitespace=False) == obj


def test_carriage_returns_do_not_change_pretty_print_line_endings():
    obj = {'root': {'item': 'before\rafter'}}
    xml = unparse(obj, pretty=True, newl='\r\n')

    assert '\r\n\t<item>before&#13;after</item>\r\n' in xml
    assert parse(xml) == obj
