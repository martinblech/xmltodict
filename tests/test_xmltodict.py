from xmltodict import parse, ParsingInterrupted
import collections
import pytest
from io import BytesIO

from xml.parsers.expat import ParserCreate
from xml.parsers import expat


def test_string_vs_file():
    xml = '<a>data</a>'
    assert parse(xml) == parse(BytesIO(xml.encode('ascii')))


@pytest.mark.parametrize('chunks', [
    ['<a>', 'café', '</a>'],
    [b'<a>caf\xc3', b'\xa9</a>'],
])
def test_chunk_iterator(chunks):
    assert parse(iter(chunks)) == {'a': 'café'}


def test_incomplete_chunk_iterator():
    with pytest.raises(expat.ExpatError):
        parse(iter(['<a>']))


def test_minimal():
    assert parse('<a/>') == {'a': None}
    assert parse('<a/>', force_cdata=True) == {'a': None}


def test_simple():
    assert parse('<a>data</a>') == {'a': 'data'}


def test_force_cdata():
    assert parse('<a>data</a>', force_cdata=True) == {'a': {'#text': 'data'}}


def test_selective_force_cdata_tuple():
    xml = "<a><b>data1</b><c>data2</c><d>data3</d></a>"
    # Test with tuple of specific element names
    result = parse(xml, force_cdata=("b", "d"))
    expected = {
        "a": {"b": {"#text": "data1"}, "c": "data2", "d": {"#text": "data3"}}
    }
    assert result == expected


def test_selective_force_cdata_single_element():
    xml = "<a><b>data1</b><c>data2</c></a>"
    # Test with single element name
    result = parse(xml, force_cdata=("b",))
    expected = {"a": {"b": {"#text": "data1"}, "c": "data2"}}
    assert result == expected


def test_selective_force_cdata_empty_tuple():
    xml = "<a><b>data1</b><c>data2</c></a>"
    # Test with empty tuple (should behave like force_cdata=False)
    result = parse(xml, force_cdata=())
    expected = {"a": {"b": "data1", "c": "data2"}}
    assert result == expected


def test_selective_force_cdata_callable():
    xml = "<a><b>data1</b><c>data2</c><d>data3</d></a>"

    # Test with callable function
    def should_force_cdata(path, key, value):
        return key in ["b", "d"]

    result = parse(xml, force_cdata=should_force_cdata)
    expected = {
        "a": {"b": {"#text": "data1"}, "c": "data2", "d": {"#text": "data3"}}
    }
    assert result == expected


def test_selective_force_cdata_nested_elements():
    xml = "<a><b><c>data1</c></b><d>data2</d></a>"
    # Test with nested elements - only 'c' should be forced
    result = parse(xml, force_cdata=("c",))
    expected = {"a": {"b": {"c": {"#text": "data1"}}, "d": "data2"}}
    assert result == expected


def test_selective_force_cdata_with_attributes():
    xml = '<a><b attr="value">data1</b><c>data2</c></a>'
    # Test with attributes - force_cdata should still work
    result = parse(xml, force_cdata=("b",))
    expected = {"a": {"b": {"@attr": "value", "#text": "data1"}, "c": "data2"}}
    assert result == expected


def test_selective_force_cdata_backwards_compatibility():
    xml = "<a><b>data1</b><c>data2</c></a>"
    # Test that boolean True still works (backwards compatibility)
    result_true = parse(xml, force_cdata=True)
    expected_true = {"a": {"b": {"#text": "data1"}, "c": {"#text": "data2"}}}
    assert result_true == expected_true

    # Test that boolean False still works (backwards compatibility)
    result_false = parse(xml, force_cdata=False)
    expected_false = {"a": {"b": "data1", "c": "data2"}}
    assert result_false == expected_false


def test_custom_cdata():
    assert parse('<a>data</a>', force_cdata=True, cdata_key='_CDATA_') == {'a': {'_CDATA_': 'data'}}


def test_list():
    assert parse('<a><b>1</b><b>2</b><b>3</b></a>') == {'a': {'b': ['1', '2', '3']}}


def test_attrib():
    assert parse('<a href="xyz"/>') == {'a': {'@href': 'xyz'}}


def test_skip_attrib():
    assert parse('<a href="xyz"/>', xml_attribs=False) == {'a': None}


def test_custom_attrib():
    assert parse('<a href="xyz"/>', attr_prefix='!') == {'a': {'!href': 'xyz'}}


def test_attrib_and_cdata():
    assert parse('<a href="xyz">123</a>') == {'a': {'@href': 'xyz', '#text': '123'}}


def test_semi_structured():
    assert parse('<a>abc<b/>def</a>') == {'a': {'b': None, '#text': 'abcdef'}}
    assert parse('<a>abc<b/>def</a>', cdata_separator='\n') == {'a': {'b': None, '#text': 'abc\ndef'}}


@pytest.mark.parametrize('xml, expected', [
    ('<a>hello &amp; <![CDATA[world]]>!</a>', 'hello & world!'),
    ('<a>' + 'x' * 20000 + '</a>', 'x' * 20000),
    ('<a>left<b>inner<c/>tail</b>right</a>',
     {'b': {'c': None, '#text': 'inner|tail'}, '#text': 'left|right'}),
    ('<a>left<!--note-->right</a>',
     {'#comment': 'note', '#text': 'left|right'}),
    ('<a><b/>tail</a>', {'b': None, '#text': 'tail'}),
    ('<a>head<b/></a>', {'b': None, '#text': 'head'}),
    ('<a><b/></a>', {'b': None}),
    ('<a>head<b/><c/>tail</a>', {'b': None, 'c': None, '#text': 'head|tail'}),
], ids=['entities', 'large-text', 'nested', 'comment', 'tail', 'head',
        'no-text', 'adjacent-children'])
@pytest.mark.parametrize('input_mode', ['string', 'file', 'generator'])
@pytest.mark.parametrize('item_depth', [0, 1])
def test_cdata_separator_ignores_input_chunks(xml, expected, input_mode, item_depth):
    if input_mode == 'file':
        xml_input = BytesIO(xml.encode('utf-8'))
    elif input_mode == 'generator':
        xml_input = (xml[i:i + 3] for i in range(0, len(xml), 3))
    else:
        xml_input = xml
    items = []
    result = parse(xml_input, cdata_separator='|', process_comments=True,
                   item_depth=item_depth,
                   item_callback=lambda path, item: items.append(item) or True)
    if item_depth:
        assert result is None
        assert items == [expected]
    else:
        assert result == {'a': expected}


def test_nested_semi_structured():
    assert parse('<a>abc<b>123<c/>456</b>def</a>') == {'a': {'#text': 'abcdef', 'b': {'#text': '123456', 'c': None}}}


def test_skip_whitespace():
    xml = """
    <root>


      <emptya>           </emptya>
      <emptyb attr="attrvalue">


      </emptyb>
      <value>hello</value>
    </root>
    """
    assert parse(xml) == {'root': {'emptya': None, 'emptyb': {'@attr': 'attrvalue'}, 'value': 'hello'}}


def test_keep_whitespace():
    xml = "<root> </root>"
    assert parse(xml) == dict(root=None)
    assert parse(xml, strip_whitespace=False) == dict(root=' ')


def test_streaming():
    def cb(path, item):
        cb.count += 1
        assert path == [('a', {'x': 'y'}), ('b', None)]
        assert item == str(cb.count)
        return True
    cb.count = 0
    parse('<a x="y"><b>1</b><b>2</b><b>3</b></a>', item_depth=2, item_callback=cb)
    assert cb.count == 3


def test_streaming_interrupt():
    def cb(path, item):
        return False
    with pytest.raises(ParsingInterrupted):
        parse('<a>x</a>', item_depth=1, item_callback=cb)


def test_streaming_generator():
    def cb(path, item):
        cb.count += 1
        assert path == [('a', {'x': 'y'}), ('b', None)]
        assert item == str(cb.count)
        return True
    cb.count = 0
    parse((n for n in '<a x="y"><b>1</b><b>2</b><b>3</b></a>'), item_depth=2, item_callback=cb)
    assert cb.count == 3


def test_streaming_returns_none():
    # When streaming (item_depth > 0), parse should return None
    def cb(path, item):
        return True

    result = parse("<a><b>1</b><b>2</b></a>", item_depth=2, item_callback=cb)
    assert result is None


def _stream(xml, depth, **kwargs):
    items = []
    parse(xml, item_depth=depth,
          item_callback=lambda path, item: items.append(item) or True,
          **kwargs)
    return items


def test_streaming_text_with_attrs():
    # char data was dropped when the streamed item had attributes (#257)
    xml = '<items><item id="1">hello</item></items>'
    assert _stream(xml, 2) == [{'@id': '1', '#text': 'hello'}]


def test_streaming_text_postprocessor():
    def postprocessor(path, key, value):
        if key == '#text':
            assert path == [('items', None), ('item', {'id': '1'})]
            return 'text', value.upper()
        return key, value

    xml = '<items><item id="1">hello</item></items>'
    assert _stream(xml, 2, postprocessor=postprocessor) == \
        [{'@id': '1', 'text': 'HELLO'}]


def test_streaming_text_with_children():
    xml = '<a>free text<b>1</b><b>2</b></a>'
    assert _stream(xml, 1) == [{'b': ['1', '2'], '#text': 'free text'}]
    xml = '<items><item><sub>x</sub>tail</item></items>'
    assert _stream(xml, 2) == [{'sub': 'x', '#text': 'tail'}]


def test_streaming_text_whitespace():
    xml = '<items><item id="1"> spaced </item></items>'
    assert _stream(xml, 2) == [{'@id': '1', '#text': 'spaced'}]
    assert _stream(xml, 2, strip_whitespace=False) == \
        [{'@id': '1', '#text': ' spaced '}]
    # whitespace-only text is stripped to nothing, like non-streaming parse
    xml = '<items><item id="1"> </item></items>'
    assert _stream(xml, 2) == [{'@id': '1'}]


def test_streaming_force_cdata_and_cdata_key():
    xml = '<items><item>x</item></items>'
    assert _stream(xml, 2, force_cdata=True) == [{'#text': 'x'}]
    xml = '<items><item id="1">x</item></items>'
    assert _stream(xml, 2, cdata_key='$') == [{'@id': '1', '$': 'x'}]


def test_streaming_matches_nonstreaming():
    docs = [
        '<r><item>plain</item></r>',
        '<r><item id="1">text</item><item>only</item></r>',
        '<r><item a="1"><c>x</c>tail</item><item a="2">lead<c>y</c></item></r>',
        '<r><item><sub><deep d="3">v</deep></sub>mixed</item></r>',
        '<r><item> </item><item id="1"> </item></r>',
    ]
    for xml in docs:
        expected = parse(xml)['r']['item']
        if not isinstance(expected, list):
            expected = [expected]
        assert _stream(xml, 2) == expected, xml


def test_streaming_random_docs_match_nonstreaming():
    import random
    rnd = random.Random(20260715)
    for _ in range(200):
        items = []
        for i in range(rnd.randint(1, 4)):
            attr = f' id="{i}"' if rnd.random() < 0.5 else ''
            children = ''.join(f'<c{j}>v{j}</c{j}>'
                               for j in range(rnd.randint(0, 2)))
            text = rnd.choice(['', ' ', 'txt', 'a b'])
            if rnd.random() < 0.5:
                body = text + children
            else:
                body = children + text
            items.append(f'<item{attr}>{body}</item>')
        xml = f"<r>{''.join(items)}</r>"
        expected = parse(xml)['r']['item']
        if not isinstance(expected, list):
            expected = [expected]
        assert _stream(xml, 2) == expected, xml


def test_postprocessor():
    def postprocessor(path, key, value):
        try:
            return key + ':int', int(value)
        except (ValueError, TypeError):
            return key, value
    assert {'a': {'b:int': [1, 2], 'b': 'x'}} == parse('<a><b>1</b><b>2</b><b>x</b></a>', postprocessor=postprocessor)


def test_postprocessor_attribute():
    def postprocessor(path, key, value):
        try:
            return key + ':int', int(value)
        except (ValueError, TypeError):
            return key, value
    assert {'a': {'@b:int': 1}} == parse('<a b="1"/>', postprocessor=postprocessor)


def test_postprocessor_skip():
    def postprocessor(path, key, value):
        if key == 'b':
            value = int(value)
            if value == 3:
                return None
        return key, value
    assert {'a': {'b': [1, 2]}} == parse('<a><b>1</b><b>2</b><b>3</b></a>', postprocessor=postprocessor)


def test_unicode():
    value = chr(39321)
    assert {'a': value} == parse(f'<a>{value}</a>')


def test_encoded_string():
    value = chr(39321)
    xml = f'<a>{value}</a>'
    assert parse(xml) == parse(xml.encode('utf-8'))


def test_namespace_support():
    xml = """
    <root xmlns="http://defaultns.com/"
          xmlns:a="http://a.com/"
          xmlns:b="http://b.com/"
          version="1.00">
      <x a:attr="val">1</x>
      <a:y>2</a:y>
      <b:z>3</b:z>
    </root>
    """
    d = {
        'http://defaultns.com/:root': {
            '@version': '1.00',
            '@xmlns': {
                '': 'http://defaultns.com/',
                'a': 'http://a.com/',
                'b': 'http://b.com/',
            },
            'http://defaultns.com/:x': {
                '@http://a.com/:attr': 'val',
                '#text': '1',
            },
            'http://a.com/:y': '2',
            'http://b.com/:z': '3',
        }
    }
    res = parse(xml, process_namespaces=True)
    assert res == d


def test_namespace_collapse():
    xml = """
    <root xmlns="http://defaultns.com/"
          xmlns:a="http://a.com/"
          xmlns:b="http://b.com/"
          version="1.00">
      <x a:attr="val">1</x>
      <a:y>2</a:y>
      <b:z>3</b:z>
    </root>
    """
    namespaces = {
        'http://defaultns.com/': '',
        'http://a.com/': 'ns_a',
    }
    d = {
        'root': {
            '@version': '1.00',
            '@xmlns': {
                '': 'http://defaultns.com/',
                'a': 'http://a.com/',
                'b': 'http://b.com/',
            },
            'x': {
                '@ns_a:attr': 'val',
                '#text': '1',
            },
            'ns_a:y': '2',
            'http://b.com/:z': '3',
        },
    }
    res = parse(xml, process_namespaces=True, namespaces=namespaces)
    assert res == d


def test_namespace_collapse_all():
    xml = """
    <root xmlns="http://defaultns.com/"
          xmlns:a="http://a.com/"
          xmlns:b="http://b.com/"
          version="1.00">
      <x a:attr="val">1</x>
      <a:y>2</a:y>
      <b:z>3</b:z>
    </root>
    """
    namespaces = collections.defaultdict(lambda: None)
    d = {
        'root': {
            '@version': '1.00',
            '@xmlns': {
                '': 'http://defaultns.com/',
                'a': 'http://a.com/',
                'b': 'http://b.com/',
            },
            'x': {
                '@attr': 'val',
                '#text': '1',
            },
            'y': '2',
            'z': '3',
        },
    }
    res = parse(xml, process_namespaces=True, namespaces=namespaces)
    assert res == d


def test_namespace_ignore():
    xml = """
    <root xmlns="http://defaultns.com/"
          xmlns:a="http://a.com/"
          xmlns:b="http://b.com/"
          version="1.00">
      <x>1</x>
      <a:y>2</a:y>
      <b:z>3</b:z>
    </root>
    """
    d = {
        'root': {
            '@xmlns': 'http://defaultns.com/',
            '@xmlns:a': 'http://a.com/',
            '@xmlns:b': 'http://b.com/',
            '@version': '1.00',
            'x': '1',
            'a:y': '2',
            'b:z': '3',
        },
    }
    assert parse(xml) == d


def test_force_list_basic():
    xml = """
    <servers>
      <server>
        <name>server1</name>
        <os>os1</os>
      </server>
    </servers>
    """
    expectedResult = {
        'servers': {
            'server': [
                {
                    'name': 'server1',
                    'os': 'os1',
                },
            ],
        }
    }
    assert parse(xml, force_list=('server',)) == expectedResult


def test_force_list_callable():
    xml = """
    <config>
        <servers>
          <server>
            <name>server1</name>
            <os>os1</os>
          </server>
        </servers>
        <skip>
            <server></server>
        </skip>
    </config>
    """

    def force_list(path, key, value):
        """Only return True for servers/server, but not for skip/server."""
        if key != 'server':
            return False
        return path and path[-1][0] == 'servers'

    expectedResult = {
        'config': {
            'servers': {
                'server': [
                    {
                        'name': 'server1',
                        'os': 'os1',
                    },
                ],
            },
            'skip': {
                'server': None,
            },
        },
    }
    assert parse(xml, force_list=force_list, dict_constructor=dict) == expectedResult


def test_disable_entities_true_rejects_xmlbomb():
    xml = """
    <!DOCTYPE xmlbomb [
        <!ENTITY a "1234567890" >
        <!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;">
        <!ENTITY c "&b;&b;&b;&b;&b;&b;&b;&b;">
    ]>
    <bomb>&c;</bomb>
    """
    with pytest.raises(ValueError, match="entities are disabled"):
        parse(xml, disable_entities=True)


def test_disable_entities_false_returns_xmlbomb():
    xml = """
    <!DOCTYPE xmlbomb [
        <!ENTITY a "1234567890" >
        <!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;">
        <!ENTITY c "&b;&b;&b;&b;&b;&b;&b;&b;">
    ]>
    <bomb>&c;</bomb>
    """
    bomb = "1234567890" * 64
    expectedResult = {'bomb': bomb}
    assert parse(xml, disable_entities=False) == expectedResult


def test_external_entity():
    xml = """
    <!DOCTYPE external [
        <!ENTITY ee SYSTEM "http://www.python.org/">
    ]>
    <root>&ee;</root>
    """
    with pytest.raises(ValueError, match="entities are disabled"):
        parse(xml)
    assert parse(xml, disable_entities=False) == {"root": None}


def test_external_entity_with_custom_expat():
    xml = """
    <!DOCTYPE external [
        <!ENTITY ee SYSTEM "http://www.python.org/">
    ]>
    <root>&ee;</root>
    """

    class CustomExpat:
        def __init__(self, external_entity_result):
            self.external_entity_result = external_entity_result

        def ParserCreate(self, *args, **kwargs):
            parser = ParserCreate(*args, **kwargs)

            def _handler(*args, **kwargs):
                return self.external_entity_result

            parser.ExternalEntityRefHandler = _handler
            return parser

        ExpatError = expat.ExpatError

    with pytest.raises(expat.ExpatError):
        parse(xml, disable_entities=False, expat=CustomExpat(0))
    assert parse(xml, disable_entities=False, expat=CustomExpat(1)) == {"root": None}
    with pytest.raises(ValueError):
        assert parse(xml, disable_entities=True, expat=CustomExpat(1))
    with pytest.raises(ValueError):
        assert parse(xml, disable_entities=True, expat=CustomExpat(0))


def test_disable_entities_true_allows_doctype_without_entities():
    xml = """<?xml version='1.0' encoding='UTF-8'?>
    <!DOCTYPE data SYSTEM "diagram.dtd">
    <foo>bar</foo>
    """
    assert parse(xml, disable_entities=True) == {"foo": "bar"}
    assert parse(xml, disable_entities=False) == {"foo": "bar"}


def test_disable_entities_allows_comments_by_default():
    xml = """
    <a>
        <!-- ignored -->
        <b>1</b>
    </a>
    """
    assert parse(xml) == {'a': {'b': '1'}}


def test_comments():
    xml = """
    <a>
      <b>
        <!-- b comment -->
        <c>
            <!-- c comment -->
            1
        </c>
        <d>2</d>
      </b>
    </a>
    """
    expectedResult = {
        'a': {
            'b': {
                '#comment': 'b comment',
                'c': {

                    '#comment': 'c comment',
                    '#text': '1',
                },
                'd': '2',
            },
        }
    }
    assert parse(xml, process_comments=True) == expectedResult


def test_streaming_with_comments_and_attrs():
    xml = """
    <a>
        <b attr1="value">
            <!-- note -->
            <c>cdata</c>
        </b>
    </a>
    """

    def handler(path, item):
        expected = {
            "@attr1": "value",
            "#comment": "note",
            "c": "cdata",
        }
        assert expected == item
        return True

    parse(xml, item_depth=2, item_callback=handler, process_comments=True)


@pytest.mark.parametrize("separator", ["", "\n    ", "<!-- separator -->"])
@pytest.mark.parametrize("depth", [2, 3])
def test_streaming_memory_usage(separator, depth):
    # Guard against re-introducing accumulation of streamed items into parent
    try:
        import tracemalloc
    except ImportError:
        pytest.skip("tracemalloc not available")

    def xml_gen(num_items):
        yield "<a>"
        if depth == 3:
            yield "<container>"
        # generate many children with attribute and text
        for i in range(num_items):
            yield separator
            yield f'<b attr="v">{i % 10}</b>'
        if depth == 3:
            yield "</container>"
        yield "</a>"

    def measure_peak(num_items):
        count = 0

        def cb(path, item):
            nonlocal count
            count += 1
            return True

        tracemalloc.start()
        try:
            parse(xml_gen(num_items), item_depth=depth, item_callback=cb,
                  process_comments=True)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        assert count == num_items
        return peak

    # Compare growth rather than imposing an interpreter-specific limit on
    # parser setup. Retaining separators or comments grows by over 1 MiB.
    small_peak = measure_peak(1000)
    large_peak = measure_peak(20000)
    assert large_peak < small_peak + 64 * 1024, (small_peak, large_peak)


@pytest.mark.parametrize("strip_whitespace", [True, False])
@pytest.mark.parametrize("input_mode", ["string", "file", "generator"])
def test_streaming_ignores_parent_data(strip_whitespace, input_mode):
    xml = ('<!-- before --><a id="root">parent text<!-- parent -->'
           '<b id="first"><!-- inside --> value <c>child</c></b>'
           'between<!-- separator --><b id="second">next</b>'
           'tail</a><!-- after -->')
    items = []

    def cb(path, item):
        items.append((list(path), item))
        return True

    if input_mode == "file":
        xml = BytesIO(xml.encode('utf-8'))
    elif input_mode == "generator":
        xml = (character for character in xml)
    result = parse(xml, item_depth=2, item_callback=cb,
                   process_comments=True, strip_whitespace=strip_whitespace)

    assert result is None
    assert items == [
        ([('a', {'id': 'root'}), ('b', {'id': 'first'})],
         {'@id': 'first',
          '#comment': 'inside' if strip_whitespace else ' inside ',
          'c': 'child',
          '#text': 'value' if strip_whitespace else ' value '}),
        ([('a', {'id': 'root'}), ('b', {'id': 'second'})],
         {'@id': 'second', '#text': 'next'}),
    ]


def test_streaming_postprocesses_discarded_comments():
    calls = []
    items = []
    list_calls = []

    def force_list(path, key, value):
        list_calls.append((key, value))
        return True

    def postprocess(path, key, value):
        calls.append(([name for name, _ in path], key, value))
        return key, value.upper()

    xml = ('<!-- before --><root><!-- parent -->'
           '<row><!-- child --></row></root><!-- after -->')
    assert parse(xml, process_comments=True, comment_key='note',
                 postprocessor=postprocess, force_list=force_list, item_depth=2,
                 item_callback=lambda path, item: items.append(item) or True) is None
    assert calls == [([], 'note', 'before'), (['root'], 'note', 'parent'),
                     (['root', 'row'], 'note', 'child'), ([], 'note', 'after')]
    assert list_calls == [('note', 'CHILD')]
    assert items == [{'note': ['CHILD']}]


def test_streaming_attrs():
    xml = """
    <a>
        <b attr1="value">
            <c>cdata</c>
        </b>
    </a>
    """
    def handler(path, item):
        expected = {
            '@attr1': 'value',
            'c': 'cdata'
        }
        assert expected == item
        return True

    parse(xml, item_depth=2, item_callback=handler)


def test_namespace_on_root_without_other_attrs():
    xml = """
    <MyXML xmlns="http://www.xml.org/schemas/Test">
        <Tag1>Text1</Tag1>
        <Tag2 attr2="en">Text2</Tag2>
        <Tag3>Text3</Tag3>
        <Tag4 attr4="en">Text4</Tag4>
    </MyXML>
    """
    namespaces = {
        "http://www.xml.org/schemas/Test": None,
    }
    expected = {
        "MyXML": {
            "@xmlns": {"": "http://www.xml.org/schemas/Test"},
            "Tag1": "Text1",
            "Tag2": {"@attr2": "en", "#text": "Text2"},
            "Tag3": "Text3",
            "Tag4": {"@attr4": "en", "#text": "Text4"},
        }
    }
    assert parse(xml, process_namespaces=True, namespaces=namespaces) == expected


def test_force_list_true_applies_to_all_keys():
    xml = "<a><b>1</b><b>2</b><c>x</c></a>"
    expected = {"a": [{"b": ["1", "2"], "c": ["x"]}]}
    assert parse(xml, force_list=True) == expected


def test_defaultdict_constructor_does_not_create_missing_values():
    from collections import defaultdict
    from functools import partial

    for factory in (dict, list):
        result = parse('<a id="x"><b>1</b><b>2</b><c>3</c></a>',
                       dict_constructor=partial(defaultdict, factory))
        assert result == {'a': {'@id': 'x', 'b': ['1', '2'], 'c': '3'}}
        assert isinstance(result, defaultdict)
        assert isinstance(result['a'], defaultdict)


def test_defaultdict_constructor_with_force_list_and_postprocessor():
    from collections import defaultdict
    from functools import partial

    result = parse('<a><b>1</b><c>2</c></a>',
                   dict_constructor=partial(defaultdict, dict),
                   force_list=('b',), postprocessor=lambda p, k, v: (k, v) if k != 'c' else None)
    assert result == {'a': {'b': ['1']}}


def test_postprocessor_list_values_are_not_merged_with_siblings():
    shared = ['a', 'b']

    def postprocessor(path, key, value):
        if key == 'tags':
            return key, shared if value == 'a,b' else value.split(',')
        return key, value

    xml = '<r><tags>a,b</tags><tags>c</tags></r>'
    assert parse(xml, postprocessor=postprocessor) == {
        'r': {'tags': [['a', 'b'], ['c']]},
    }
    assert shared == ['a', 'b']

    xml = '<r><tags>c</tags><tags>a,b</tags><tags>d</tags></r>'
    assert parse(xml, postprocessor=postprocessor) == {
        'r': {'tags': [['c'], ['a', 'b'], ['d']]},
    }
    assert shared == ['a', 'b']


def test_postprocessor_list_values_with_force_list():
    def postprocessor(path, key, value):
        return key, value.split(',') if key == 'tags' else value

    xml = '<r><tags>a,b</tags><tags>c</tags></r>'
    assert parse(xml, postprocessor=postprocessor, force_list=('tags',)) == {
        'r': {'tags': [['a', 'b'], ['c']]},
    }


def test_streaming_postprocessor_list_values_are_not_merged():
    def postprocessor(path, key, value):
        return key, value.split(',') if key == 'tags' else value

    items = []
    xml = '<r><i><tags>a,b</tags><tags>c</tags></i></r>'
    parse(xml, postprocessor=postprocessor, item_depth=2,
          item_callback=lambda path, item: items.append(item) or True)
    assert items == [{'tags': [['a', 'b'], ['c']]}]


def test_postprocessor_list_comment_is_not_merged():
    def postprocessor(path, key, value):
        return key, value.split(',') if key == '#comment' else value

    xml = '<r><!--a,b--><!--c--></r>'
    assert parse(xml, process_comments=True, postprocessor=postprocessor) == {
        'r': {'#comment': [['a', 'b'], ['c']]},
    }


def test_postprocessor_list_cdata_uses_child_list_keys():
    # The cdata of <i> is pushed into <i>'s dict after the parser has gone
    # back to the parent's state, so it must be checked against <i>'s own
    # list keys, not the parent's.
    def postprocessor(path, key, value):
        return key, [value] if key == 'x' and isinstance(value, str) else value

    xml = '<r><x>one</x><x>two</x><i><x>three</x>tail</i></r>'
    result = parse(xml, cdata_key='x', postprocessor=postprocessor)
    assert result['r']['x'] == [['one'], ['two']]
    assert result['r']['i']['x'] == [['three'], ['tail']]

    xml = '<r><i><x>one</x><x>two</x>tail</i></r>'
    result = parse(xml, cdata_key='x', postprocessor=postprocessor)
    assert result['r']['i']['x'] == [['one'], ['two'], ['tail']]


def test_key_normalizing_dict_constructor_groups_siblings():
    class CaseInsensitiveDict(dict):
        def __setitem__(self, key, value):
            super().__setitem__(key.lower(), value)

        def __getitem__(self, key):
            return super().__getitem__(key.lower())

        def __contains__(self, key):
            return super().__contains__(key.lower())

    xml = '<r><A>1</A><a>2</a><A>3</A></r>'
    assert parse(xml, dict_constructor=CaseInsensitiveDict) == {
        'r': {'a': ['1', '2', '3']},
    }
