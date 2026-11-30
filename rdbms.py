from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Callable, Generator, Iterable

type Terminal = Callable[[Token], bool]
type grammartype = dict[str, list[list[str | Terminal]]]

from typing import Callable

START_SYMBOL = "^"

from functools import wraps

def hook_str_of_function(func:Terminal, display_text:str):
    setattr(func, "__str__", lambda : display_text)
    return func

def string_literal(token:Token) -> bool:
    return token[0] == 'string_literal'
hook_str_of_function(string_literal, 'string_literal')

def decimal(token:Token) -> bool:
    return token[0] == 'number'
hook_str_of_function(decimal, 'decimal')

protected_identifiers = set()

def literal_identifier(s:str):
    protected_identifiers.add(s.casefold())

    def predicate(token:Token) -> bool:
        return token[0] == 'identifier' and token[1] == s
    return hook_str_of_function(predicate, s)

def identifier(token:Token):
    return token[0] == 'identifier' and token[1].casefold() not in protected_identifiers
hook_str_of_function(identifier, 'identifier')

def special_char(s:str):
    def predicate(token:Token) -> bool:
        return token[0] == 'char' and token[1] in s
    return hook_str_of_function(predicate, s)

literal = special_char

arithmetic_grammar = {
    START_SYMBOL: [["sum"]],
    "sum": [["product"], ["sum", special_char("+"), "sum"]],
    "product": [["factor"], ["product", special_char("*"), "product"]],
    "factor": [[decimal], [special_char("("), "sum", special_char(")")]],
}


# earley parser somehow works for all three of these? 
# i thought that ambiguous grammars would break the parser, but clearly some ambiguous grammars work just fine
left_recursive_test_grammar = {
    START_SYMBOL: [["list"]],
    "list": [
        [decimal],
        ["list", special_char(','), decimal]
    ]
}
right_recursive_test_grammar = {
    START_SYMBOL: [["list"]],
    "list": [
        [decimal],
        [decimal, special_char(','), "list"]
    ]
}
ambiguous_recursive_test_grammar = {
    START_SYMBOL: [["list"]],
    "list": [
        [decimal],
        ["list", special_char(','), "list"]
    ]
}

def sql_keyword(keyword:str):
    assert ' ' not in keyword, f'sql keyword cannot contain a space: {keyword}'
    
    protected_identifiers.add(keyword.casefold())

    def predicate(token:Token) -> bool:
        return token[0] == 'identifier' and token[1].casefold() == keyword.casefold()
    return hook_str_of_function(predicate, keyword.upper())

import itertools
# https://stackoverflow.com/questions/1482308/how-to-get-all-subsets-of-a-set-powerset
def powerset(iterable):
    "powerset([1,2,3]) --> () (1,) (2,) (3,) (1,2) (1,3) (2,3) (1,2,3)"
    s = list(iterable)
    return itertools.chain.from_iterable(itertools.combinations(s, r) for r in range(len(s)+1))

# i don't like this but it makes it easier to write SELECT
def expand_optionals(production: list[str | Terminal | list[str | Terminal]]) -> Generator[list[str | Terminal]]:
    num_optionals = sum(1 for x in production if isinstance(x, list))

    for chosen_optionals in powerset(range(num_optionals)) :
        optional_idx = 0
        out_production: list[str | Terminal] = []
        for x in production :
            if isinstance(x, list):
                if optional_idx in chosen_optionals :
                    out_production += x
                optional_idx += 1
            else:
                out_production.append(x)
        yield out_production

def listify_nonterminal(
        element: str, 
        separator:str | Terminal = special_char(','), 
        separator_optional:bool = True, 
        allow_separator_at_end:bool = False,
        recursion="right"
    ) -> grammartype:
    productions:list[list[str | Terminal]] = [
        [element], 
        [element + "_list", separator, element], 
        [element + "_list", element]
    ]
    if recursion == "left":
        print("warning, left recursion is really bad lol")
    if recursion == "right":
        productions = [x[::-1] for x in productions]
    if not separator_optional :
        productions.pop()
    if allow_separator_at_end :
        productions.append([element, separator])
    return {(element + "_list"): productions}

assert list(expand_optionals(["a", ["b", "c"], "d", ["e"]])) == [["a", "d"], ["a", "b", "c", "d"], ["a", "d", "e"], ["a", "b", "c", "d", "e"]]


# scalar: literal number or string
# scalar_expression: string or equation or attribute
# condition: boolean that might depend on identifiers
# numeric_expression: equation
# number: an int or float
# attribute: table.column or column
# attribute_list
# scalar_expression_list
sql_expression_grammar:grammartype = {
    "boolean_expression": [
        ["disjunct"]
    ],
    "disjunct":[
        ["conjunct", sql_keyword('or'), "disjunct"],
        ["conjunct"]
    ],
    "conjunct":[
        ["not", sql_keyword('and'), "conjunct"],
        ["not"]
    ],
    "not": [
        ["boolean_factor"],
        [sql_keyword('not'), "boolean_factor",]
    ],
    "boolean_factor": [
        [special_char('('), "boolean_expression", special_char(')')],
        ["condition"],
    ],

    "condition":[
        ["boolean_literal"],
        ["scalar_expression", special_char('<>'), "scalar_expression"],
        ["scalar_expression", special_char('='), "scalar_expression"],
        ["scalar_expression", special_char('<>'), special_char('='), "scalar_expression"],
        ["scalar_expression", special_char('='), special_char('='), "scalar_expression"],
    ],

    "boolean_literal": [
        [sql_keyword("true")],
        [sql_keyword("false")]
    ],

    "scalar": [
        ["number"],
        [string_literal]
    ],

    "scalar_expression": [
        ["numeric_expression"],
        [string_literal],
    ],

    "aggregate": [
        [sql_keyword("COUNT"), special_char('('), special_char('*'), special_char(')')],
        [sql_keyword("COUNT"), special_char('('), "boolean_expression", special_char(')')],
        [sql_keyword("COUNT"), special_char('('), "scalar_expression", special_char(')')],
        [sql_keyword("AVG"), special_char('('), "numeric_expression", special_char(')')],
        [sql_keyword("MIN"), special_char('('), "scalar_expression", special_char(')')],
        [sql_keyword("MAX"), special_char('('), "scalar_expression", special_char(')')],
    ],

    "numeric_expression": [
        ["additive"]
    ],

    "additive": [
        ["multiplicative", special_char('+-'), "additive"],
        ["multiplicative"],
    ],
    "multiplicative": [
        ["unm", special_char('*/'), "multiplicative"],
        ["unm"],
    ],
    "unm": [
        ["factor"],
        [special_char('-'), "factor"],
    ],
    "factor": [
        [special_char('('), "additive", special_char(')')],
        ["number"],
        ["attribute"],
        ["aggregate"]
    ],
    "number":[
        [decimal],
        [decimal, special_char('.'), decimal],
        [special_char('.'), decimal],
    ],
    "attribute": [
        [identifier],
        [identifier, special_char('.'), identifier],
    ],

    **listify_nonterminal("attribute"),
    **listify_nonterminal("scalar_expression"),
    "identifier_list": [
        [identifier],
        [identifier, "identifier_list"],
        [identifier, special_char(','), "identifier_list"]
    ]
}

sql_grammar:grammartype = {
    **sql_expression_grammar,

    START_SYMBOL: [["statement_list"]],

    # "input": [
    #     ["statement"],
    #     ["statement", special_char(';')],
    #     ["statement", special_char(';'), "input"]
    # ],
    **listify_nonterminal("statement", separator=special_char(';'), separator_optional=False, allow_separator_at_end=True),

    "statement": [
        ["create_table"],
        ["insert"],
        ["query"],

        ["analyze"],
        ["drop_table"],
        # ["delete"]
    ],

    "query": [
        ["select"],
        ["select", "binary_relational_operator", "query"]
    ],

    "create_table": [
        [sql_keyword('CREATE'), sql_keyword('TABLE'), identifier, special_char('('), "column_def_list", special_char(')')]
    ],
    "type": [
        [sql_keyword('NUM')],
        [sql_keyword('VARCHAR')],
        [sql_keyword('VARCHAR'), special_char('('), decimal, special_char(')')]
    ],
    "column_def": [
        [identifier, "type"]
    ],
    **listify_nonterminal("column_def"),



    "insert": [
        [
            sql_keyword('INSERT'), sql_keyword('INTO'), identifier, 
            sql_keyword('VALUES'), "tuple_literal_list"
        ],
        [
            sql_keyword('INSERT'), sql_keyword('INTO'), identifier,
            special_char('('), "identifier_list", special_char(')'),
            sql_keyword('VALUES'), "tuple_literal_list"
        ]
    ],
    "tuple_literal": [
        [special_char('('), "scalar_expression_list", special_char(')')]
    ],
    **listify_nonterminal("tuple_literal"),


    "select": [
        *expand_optionals([
            sql_keyword('SELECT'),
            [sql_keyword('DISTINCT')],
            "select_result",
            ["from"],
            ["where"],
            ["groupby"],
            ["having"],
            ["orderby"],
            ["limit"]
        ]),
        *expand_optionals([
            sql_keyword('SELECT'),
            [sql_keyword('DISTINCT')],
            "select_result",
            [sql_keyword('AGGREGATE')],
            ["from"],
            ["where"],
        ])
    ],

    "select_item": [
        ["attribute"],
        ["scalar_expression", sql_keyword('AS'), identifier],
    ],
    **listify_nonterminal("select_item"),
    "select_result": [
        ["select_item_list"],
        [special_char('*')]
    ],

    "from": [
        [sql_keyword('FROM'), "table_or_subquery"],
        [sql_keyword('FROM'), "table_or_subquery", "join_clause"],
    ],
    "join_clause": [
        ["join_operator", "table_or_subquery", "join_condition"],
        ["join_operator", "table_or_subquery", "join_condition", "join_clause"],
        [special_char(','), "table_or_subquery"],
        [special_char(','), "table_or_subquery", "join_clause"]
    ],
    "table_or_subquery": [
        [identifier],
        [identifier, sql_keyword("AS"), identifier],
        [special_char('('), "query", special_char(')'), sql_keyword("AS"), identifier]
    ],
    "join_operator": [
        [sql_keyword('JOIN')],
        [sql_keyword('INNER'), sql_keyword('JOIN')],
        [sql_keyword('LEFT'), sql_keyword('JOIN')],
        [sql_keyword('CROSS'), sql_keyword('JOIN')]
    ],
    "join_condition": [
        [sql_keyword('ON'), "boolean_expression"],
    ],

    "where": [[sql_keyword('WHERE'), "boolean_expression"]],
    "groupby": [
        [sql_keyword('GROUP'), sql_keyword('BY'), "attribute_list"]
    ],

    "having": [[sql_keyword('HAVING'), "boolean_expression"]],

    "orderby": [
        [sql_keyword('ORDER'), sql_keyword('BY'), "orderby_item_list"]
    ],
    "orderby_item": [
        ["scalar_expression"],
        ["scalar_expression", sql_keyword('ASC')],
        ["scalar_expression", sql_keyword('DESC')],
    ],
    **listify_nonterminal("orderby_item"),

    "limit": [[sql_keyword('LIMIT'), "number"]],

    "binary_relational_operator": [
        [sql_keyword("UNION")], 
        [sql_keyword("UNION"), sql_keyword("ALL")], 
        [sql_keyword("INTERSECT")],
        [sql_keyword("EXCEPT")],
    ],

    "analyze": [
        [sql_keyword("ANALYZE")]
    ],

    "drop_table": [
        [sql_keyword("DROP"), sql_keyword("TABLE"), identifier]
    ]

}

from pprint import pformat
def check_grammar(grammar:grammartype):
    used = set()
    for key in grammar:
        for rule in grammar[key]:
            for symbol in rule:
                if type(symbol) == str :
                    used.add(symbol)
                    assert symbol in grammar, f"{key} -> ...{symbol}...,   {symbol} not found in grammar"
                elif isinstance(symbol, Callable):
                    assert isinstance(symbol(('identifier','aasdasd',5)), bool), f"{key} -> ...{symbol}..., {symbol} is not a function from tokens to bools"

    def production_to_str(production:list[str | Terminal]) -> str :
        return ' '.join([x.__str__() for x in production])
    def rule_to_str(rule:list[list[str | Terminal]]) -> str :
        return ' & '.join(production_to_str(x) for x in rule)

    for key1, key2 in itertools.combinations(grammar.keys(), 2) :
        if rule_to_str(grammar[key1]) == rule_to_str(grammar[key2]) :
            print(f"possibly duplicate rules {key1} and {key2}")

    for key1, key2 in itertools.combinations(grammar.keys(), 2) :
        productions1 = set(production_to_str(p) for p in grammar[key1])
        productions2 = set(production_to_str(p) for p in grammar[key2])

        intersection = productions1.intersection(productions2)
        if len(intersection) > 0 :
            print(f"possibly duplicate productions in {key1} and {key2} : {intersection}")
        
    
    unused = set(grammar.keys()).difference(used).difference({START_SYMBOL})
    if len(unused) > 0 :
        print(f"note, grammar did not use the following nonterminals: {unused}")

    def check_for_left_recursion(nonterminal:str, path:list[str]=[]):
        path = path + [nonterminal]
        left_productions = [x[0] for x in grammar[nonterminal]]
        for l in left_productions :
            if not isinstance(l, str) : continue
            if l in path :
                print('left recursive path: ', ' -> '.join(path + [l]))
            else:
                check_for_left_recursion(l, path)
    check_for_left_recursion(START_SYMBOL)

if __name__ == "__main__" :
    check_grammar(sql_grammar)





from typing import Any
from contextlib import contextmanager
from contextvars import ContextVar

type t_varchar = tuple[Literal["varchar"], int]

type t_type = type[int]|type[float]|type[bool]|type[str]|t_varchar

def is_any(inst, *types) -> bool :
    return any(isinstance(inst, t) for t in types)

def stringy_t(x): return x == str or isinstance(x, tuple)

def are_types_compatible(a:t_type, b:t_type) -> t_type | None:
    if a == b == int : return int
    if a in [int, float] and b in [int, float] : return float
    if isinstance(a, tuple) and isinstance(b, tuple) : return ("varchar", a[1]+b[1])
    if stringy_t(a) and stringy_t(b) : return str
    if a == b == bool : return bool
    return None

def sql_isinstance(x, t:t_type):
    if isinstance(t, tuple):
        return isinstance(x, str) and len(x) <= t[1]
    return isinstance(x, t)

@dataclass
class Table:

    name: str
    schema: list[ColDef]

    @dataclass
    class ColDef:
        name: str
        type: t_type
        hidden: bool = False

        def __repr__(self) -> str:
            return (self.name, getattr(self.type, '__name__', self.type)).__repr__()
        def __hash__(self) -> int:
            return self.__repr__().__hash__()
        def __eq__(self, other: object) -> bool:
            if isinstance(other, Table.ColDef) :
                return self.__repr__() == other.__repr__()
            else :
                return False

    def anonymous_coldefs(self):
        return [Table.ColDef(f'{self.name}.{c.name}', c.type) for c in self.schema]



BLOCK_SIZE = 4096
# BLOCK_SIZE = 64

# class InMemoryFilesystem:
#     BLOCK_SIZE = 4096
    
#     files: dict[str, list[bytearray]]
#     def __init__(self) -> None:
#         self.files = {}

#     def create_file(self, name:str):
#         if name in self.files :
#             raise FileExistsError()
#         self.files[name] = [bytearray(self.BLOCK_SIZE)]

#     def get_file(self, filename:str):
#         if filename not in self.files :
#             raise FileNotFoundError()
#         return self.files[filename]

#     def iter_blocks(self, filename:str):
#         if filename not in self.files :
#             raise FileNotFoundError()
#         yield from self.files[filename]

#     def grow(self, filename:str):
#         if filename not in self.files :
#             raise FileNotFoundError()
#         self.files[filename].append(bytearray(self.BLOCK_SIZE))


class Filesystem:

    class File:

        def read_block(self, i:int) -> bytearray:
            raise NotImplementedError()
        
        def write_block(self, i:int, data:bytes|bytearray):
            raise NotImplementedError()

        def close(self):
            raise NotImplementedError()

        def size_blocks(self) -> int:
            raise NotImplementedError()

        def remove(self):
            raise NotImplementedError()

        def __len__(self): return self.size_blocks()
        
    def open(self, filename:str, create_new_file:bool = True, exclusive:bool = False) -> File:
        raise NotImplementedError()


class InMemoryFilesystem(Filesystem):

    files:dict[str, InMemoryFile]
    def __init__(self):
        self.files = {}

    class InMemoryFile(Filesystem.File):

        blocks: list[bytes]
        open_count: int = 0
        fs:InMemoryFilesystem 
        filename: str

        def __init__(self, fs:InMemoryFilesystem, filename: str):
            self.blocks = []
            self.fs = fs
            self.filename = filename

        def read_block(self, i:int):
            Logging.emit_page_read()
            assert self.open_count == 1

            if 0 <= i < len(self.blocks) :
                return bytearray(self.blocks[i])
            return bytearray(b'')

        def write_block(self, i:int, data:bytes|bytearray):
            Logging.emit_page_write()
            assert self.open_count == 1

            if len(data) != BLOCK_SIZE :
                raise ValueError(f"block is not {BLOCK_SIZE} bytes: {len(data)=}")

            if 0 <= i < len(self.blocks) :
                self.blocks[i] = bytes(data)
            elif i >= len(self.blocks) :
                self.blocks.append(bytes(data))
            else :
                raise IndexError(i)

        def close(self):
            self.open_count -= 1
            assert self.open_count == 0

        def size_blocks(self):
            return len(self.blocks)

        def remove(self):
            del self.fs.files[self.filename]

    def open(self, filename:str, create_new_file:bool = True, exclusive:bool = False):
        if filename in self.files :
            if exclusive : raise FileExistsError(f'file {filename} exists')

            file = self.files[filename]
            file.open_count += 1
            return file
        else:
            if create_new_file :
                file = self.InMemoryFile(self, filename)
                self.files[filename] = file
                file.open_count += 1
                return file
            else:
                raise FileNotFoundError(filename)


import io
import os

@dataclass
class OnDiskFileystem(Filesystem):

    directory:str = "db/"
    extension:str = '.db'

    @dataclass
    class OnDiskFile(Filesystem.File):
        io:io.BufferedRandom
        path: str

        def read_block(self, i:int):
            Logging.emit_page_read()
            self.io.seek(i * BLOCK_SIZE)
            return bytearray(self.io.read(BLOCK_SIZE))

        def write_block(self, i:int, data:bytes|bytearray):
            if len(data) != BLOCK_SIZE :
                raise ValueError(f"block is not {BLOCK_SIZE} bytes: {len(data)=}")
            Logging.emit_page_write()
            i = min(i, self.size_blocks())
            self.io.seek(i * BLOCK_SIZE)
            self.io.write(data)

        def close(self):
            self.io.close()
            del self.io

        def size_blocks(self) -> int:
            self.io.seek(0, os.SEEK_END)
            return self.io.tell() // BLOCK_SIZE

        def remove(self):
            os.remove(self.path)

    def fix_directory(self):
        if self.directory[-1] not in ('/', '\\') : self.directory += '/'

    def open(self, filename:str, create_new_file:bool = True, exclusive:bool = False) -> OnDiskFile:
        self.fix_directory()
        if create_new_file :
            try :
                os.makedirs(self.directory)
            except FileExistsError :
                pass

        path = self.directory + filename + self.extension
        file = os.fdopen(os.open(path, os.O_RDWR | (os.O_CREAT * create_new_file) | (os.O_EXCL * exclusive)), 'rb+')
        assert isinstance(file, io.BufferedRandom)
        assert file.seekable()
        assert file.writable()
        assert file.readable()
        return self.OnDiskFile(file, path)

    def clean_directory(self):
        self.fix_directory()
        try :
            for file in os.listdir(self.directory) :
                if file.endswith(self.extension) :
                    os.remove(self.directory + file)
        except FileNotFoundError :
            pass


from typing import TypeVar, Generic, Hashable
LRU_KEY = TypeVar('LRU_KEY', bound=Hashable)
LRU_VALUE = TypeVar('LRU_VALUE')

# linked list with python datacasses :(
# top 10 worst ideas ever

@dataclass
class CacheItem(Generic[LRU_KEY, LRU_VALUE]):
    data: LRU_VALUE
    key: LRU_KEY

    pin_count: int = 0
    @property
    def pinned(self): return self.pin_count > 0

    next: CacheItem | None = None
    prev: CacheItem | None = None

class LRUCache(Generic[LRU_KEY, LRU_VALUE]):

    misses: int = 0
    evictions: int = 0
    hits: int = 0

    most_recently_used: CacheItem[LRU_KEY, LRU_VALUE] | None = None
    least_recently_used: CacheItem[LRU_KEY, LRU_VALUE] | None = None
    cache_index: dict[LRU_KEY, CacheItem[LRU_KEY, LRU_VALUE]]

    cache_size_limit:int

    class TooManyPinnedError(BaseException):
        pass

    def __init__(self,cache_size_limit:int = 64) -> None:
        
        self.cache_size_limit = cache_size_limit
        assert self.cache_size_limit > 1
        
        self.cache_index = {}

    def __len__(self):
        return len(self.cache_index)

    def get(self, key:LRU_KEY) -> LRU_VALUE | None:
        
        if key in self.cache_index :
            self.hits += 1
            node = self.cache_index[key]
            self.move_to_front(node)
            return node.data
        self.misses += 1
        return None

    def rawget(self, key:LRU_KEY) -> LRU_VALUE | None :
        if key in self.cache_index :
            return self.cache_index[key].data
        return None

    # return the old value if it gets replaced
    def set(self, key:LRU_KEY, val:LRU_VALUE) -> LRU_VALUE | None:
        old_data = None
        if key in self.cache_index :
            node = self.cache_index[key]
            old_data = node.data
            node.data = val
            self.hits += 1
        else :
            self.misses += 1
            if len(self) < self.cache_size_limit :
                node = CacheItem[LRU_KEY, LRU_VALUE](data=val, key=key)
            else :
                node = self.find_victim()
                if not node :
                    raise self.TooManyPinnedError()
                old_data = node.data
                del self.cache_index[node.key]
                node.data = val
                node.key = key
                self.evictions += 1

        self.move_to_front(node)
        self.cache_index[key] = node
        return old_data

    def delete_keys(self, predicate:Callable[[LRU_KEY], bool]):
        keys = list(self.cache_index.keys())
        for k in keys :
            if predicate(k):
                del self.cache_index[k]

    def delete_key(self, k:LRU_KEY):
        if k in self.cache_index :
            del self.cache_index[k]


    def move_to_front(self, node:CacheItem[LRU_KEY, LRU_VALUE]):
        if node is self.most_recently_used : return

        if node.prev :
            node.prev.next = node.next
        if node.next :
            node.next.prev = node.prev
        if self.least_recently_used is node :
            self.least_recently_used = node.prev

        node.prev = None

        if self.most_recently_used :
            node.next = self.most_recently_used
            self.most_recently_used.prev = node
        else :
            node.next = None
        
        if self.least_recently_used is None :
            self.least_recently_used = node
        
        self.most_recently_used = node


    pin_count:int = 0

    @property
    def num_pinned_pages(self) -> int:
        return sum(1 for x in self.cache_index.values() if x.pinned)

    def pin(self, key:LRU_KEY):
        if key not in self.cache_index :
            raise KeyError(key, self.cache_index.keys())
        self.cache_index[key].pin_count += 1
        self.pin_count += 1

    def unpin(self ,key:LRU_KEY):
        if key not in self.cache_index :
            raise KeyError(key, self.cache_index.keys())
        self.cache_index[key].pin_count -= 1
        self.pin_count -= 1
        assert self.pin_count >= 0

    def find_victim(self) -> CacheItem[LRU_KEY, LRU_VALUE] | None:
        node = self.least_recently_used
        while node and node.pinned : 
            node = node.prev
        return node

    def check_linked_list(self):
        
        node = self.least_recently_used
        seen_set:set[LRU_KEY] = set()
        while node : 
            if node.key in seen_set :
                raise AssertionError('circularity in linked list in backwards direction')
            seen_set.add(node.key)
            node = node.prev

        assert seen_set == set(self.cache_index.keys())

        node = self.most_recently_used
        seen_set:set[LRU_KEY] = set()
        while node : 
            if node.key in seen_set :
                raise AssertionError('circularity in linked list in forwards direction')
            seen_set.add(node.key)
            node = node.next

        assert seen_set == set(self.cache_index.keys())
        
class Landlord:
    #TODO warn whenever an empty block gets put into the page cache
    file_cache: LRUCache[str, Filesystem.File]
    page_cache: LRUCache[tuple[str, int], bytearray]

    fs: Filesystem

    def __init__(self, fs:Filesystem, num_pages_cached:int = 10, num_files_cached:int = 10) -> None:

        self.fs = fs
        self.file_cache = LRUCache[str, Filesystem.File](num_files_cached)
        self.page_cache = LRUCache[tuple[str, int], bytearray](num_pages_cached)

    @dataclass
    class RentedFile:
        filename: str
        file: Filesystem.File
        landlord: Landlord

        @property
        def page_cache(self): return self.landlord.page_cache

        @contextmanager
        def lease_page(self, i:int):
            page_key = (self.filename, i)
            page = self.page_cache.get(page_key)

            if not page :
                # TODO could make an io.readinto1 optimization here
                page = self.file.read_block(i)
                old_page = self.page_cache.set(page_key, page)
                if old_page :
                    del old_page #probably not necessary since old bytearrays will get garbage collected anyway
            self.page_cache.pin(page_key)
            try:
                # print(f'opening page {self.filename}:{i}')
                yield page
            finally:
                # print(f'closing page {self.filename}:{i}')
                self.page_cache.unpin(page_key)

        # dry violation
        @contextmanager
        def lease_slotted_page(self, i:int):
            with self.lease_page(i) as page :
                page = SlottedPage(page)
                try :
                    yield page
                finally :
                    if page.modified :
                        page.compact()
                        self.write_page(i, page.raw)
        @contextmanager
        def lease_directory_page(self, i:int):
            with self.lease_page(i) as page :
                page = DirectoryPage(page)
                try :
                    yield page
                finally :
                    if page.modified :
                        self.write_page(i, page.raw)
        
    
        def write_page(self, i:int, data:bytes|bytearray):
            page_key = (self.filename, i)

            self.file.write_block(i, data)

            buffer = self.page_cache.get(page_key)
            if buffer and len(buffer) == len(data) == BLOCK_SIZE:
                buffer[:] = data
            else :
                self.page_cache.set(page_key, bytearray(data))

        def remove(self):
            self.file.remove()
            self.landlord.page_cache.delete_keys(lambda key : key[0] == self.filename)
            self.landlord.file_cache.delete_key(self.filename)


    @contextmanager
    def lease_file(self, filename:str):
        file = self.file_cache.get(filename)

        if not file :
            file = self.fs.open(filename)
            old_file = self.file_cache.set(filename, file)
            if old_file :
                old_file.close()

        self.file_cache.pin(filename)
        try :
            # print(f'opening file {filename}')
            yield self.RentedFile(filename, file, self)
        finally :
            self.file_cache.unpin(filename)
            # print(f'closing file {filename}')
            pass

    # doesn't use the file cache but still uses the page cache
    # **keyword args is a bad idea cuase it obscures types
    def lease_file_unsafe(self, filename:str, **kwa):
        return self.RentedFile(filename, self.fs.open(filename, **kwa), self)


INTCONFIG = {"byteorder": "little", "signed": False}


# assignment says we have to use slotted/directory format

class PageFullException(BaseException):
    pass

class TooBigException(ValueError):
    pass

@dataclass
class SlottedPage:

    #  header   
    #  slot     HEADER_LENGTH
    #  slot     
    #  ...      free_start = HEADER_LENGTH + slot_count * SLOT_LENGTH
    #  ...
    #  record   free_end
    #  record

    raw: bytearray
    modified = False

    def __init__(self, raw:bytearray | None = None) -> None:
        if not raw : self.modified = True
        self.raw = raw or bytearray(b'\0'*BLOCK_SIZE)

    def initialize(self, page_id:int):
        modified = True
        self.page_id = page_id
        self.slot_count = 0
        self.free_end = len(self.raw)
        assert len(self.raw) == BLOCK_SIZE
    
    HEADER_LENGTH = 8
    SLOT_LENGTH = 4

    MAX_RECORD_SIZE = BLOCK_SIZE - HEADER_LENGTH - SLOT_LENGTH

    @property
    def page_id(self) -> int:
        return int.from_bytes(self.raw[:4], **INTCONFIG)
    @property
    def slot_count(self) -> int:
        return int.from_bytes(self.raw[4:6], **INTCONFIG)
    @property
    def free_end(self) -> int:
        return int.from_bytes(self.raw[6:8], **INTCONFIG)
    
    # is this completely useless lol
    @property
    def free_start(self) -> int:
        return self.HEADER_LENGTH + self.slot_count * self.SLOT_LENGTH


    @page_id.setter
    def page_id(self, val:int):
        self.modified = True
        self.raw[:4] = val.to_bytes(**INTCONFIG, length=4)
    @slot_count.setter
    def slot_count(self, val:int):
        self.modified = True
        self.raw[4:6] = val.to_bytes(**INTCONFIG, length=2)
    @free_end.setter
    def free_end(self, val:int):
        self.modified = True
        self.raw[6:8] = val.to_bytes(**INTCONFIG, length=2)


    @property
    def free_space(self) -> int:
        return self.free_end - self.free_start
    
    
    def read_slot(self, i:int) -> tuple[int, int] | None :
        slot_start = self.HEADER_LENGTH + i * self.SLOT_LENGTH

        record_offset = int.from_bytes(self.raw[slot_start:slot_start+2], **INTCONFIG)
        record_length = int.from_bytes(self.raw[slot_start+2:slot_start+4], **INTCONFIG)

        if record_offset == record_length == 0 : return None

        return record_offset, record_length

    def iter_records(self) -> Generator[bytes]:
        for i in range(self.slot_count) :
            
            slot = self.read_slot(i)
            if not slot : continue
            record_offset, record_length = slot

            record = bytes(self.raw)[record_offset:record_offset+record_length]
            yield record

    @classmethod
    def required_space(cls, new_record:bytes) -> int:
        return cls.SLOT_LENGTH + len(new_record)

    def add_record(self, new_record:bytes):
        if len(new_record) > self.MAX_RECORD_SIZE :
            raise TooBigException(f"attempted to insert record longer than {self.MAX_RECORD_SIZE}")
        
        required_space = self.required_space(new_record)
        if self.free_space < required_space :
            raise PageFullException()

        next_slot_start = self.free_start
        record_length = len(new_record)
        record_offset = self.free_end - record_length
        self.raw[next_slot_start:next_slot_start+2] = record_offset.to_bytes(**INTCONFIG, length=2)
        self.raw[next_slot_start+2:next_slot_start+4] = record_length.to_bytes(**INTCONFIG, length=2)
        
        self.raw[record_offset:record_offset+record_length] = new_record

        self.free_end = record_offset
        self.slot_count += 1
        self.modified = True

    def compact(self):
        records = list(self.iter_records())
        self.initialize(self.page_id)
        for record in records:
            self.add_record(record)



@dataclass
class DirectoryPage:

    raw: bytearray
    modified:bool = False

    def __init__(self, raw:bytearray | None = None) -> None:
        if not raw : self.modified = True
        self.raw = raw or bytearray(b'\0'*BLOCK_SIZE)

    HEADER_SIZE=10
    ENTRY_LENGTH = 4+2

    MAX_ENTRIES = (BLOCK_SIZE - HEADER_SIZE) // ENTRY_LENGTH

    def initialize(self, page_id:int):
        self.page_id = page_id
        self.next_dir_page = None
        self.entry_count = 0
        self.modified = True

    @property
    def page_id(self) -> int:
        return int.from_bytes(self.raw[:4], **INTCONFIG)
    @property
    def next_dir_page(self) -> int | None:
        raw = self.raw[4:8]
        return None if raw == b'\xFF\xFF\xFF\xFF' else int.from_bytes(raw, **INTCONFIG)
    @property
    def entry_count(self) -> int:
        return int.from_bytes(self.raw[8:10], **INTCONFIG)

    @page_id.setter
    def page_id(self, val:int):
        self.modified = True
        self.raw[:4] = val.to_bytes(**INTCONFIG, length=4)
    @next_dir_page.setter
    def next_dir_page(self, val:int | None):
        self.modified = True
        if val is None :
            self.raw[4:8] = b'\xFF\xFF\xFF\xFF'
        else:
            self.raw[4:8] = val.to_bytes(**INTCONFIG, length=4)
    @entry_count.setter
    def entry_count(self, val:int):
        self.modified = True
        self.raw[8:10] = val.to_bytes(**INTCONFIG, length=2)

    def __getitem__(self, key:int):
        entry_start = self.HEADER_SIZE + self.ENTRY_LENGTH * key
        if not self.HEADER_SIZE <= entry_start <= BLOCK_SIZE-self.ENTRY_LENGTH : 
            raise IndexError(
                f'index {key} is out of range: byte {entry_start} not valid\n'
                f'{entry_start} = {self.HEADER_SIZE} + {self.ENTRY_LENGTH} * {key}, '
                f'and {entry_start} is not within {self.HEADER_SIZE} and {BLOCK_SIZE-self.ENTRY_LENGTH}'
            )

        raw = self.raw[entry_start:entry_start+self.ENTRY_LENGTH]

        return int.from_bytes(raw[:4], **INTCONFIG), int.from_bytes(raw[4:6], **INTCONFIG)

    def __setitem__(self, key:int, val:tuple[int,int] ):
        entry_start = self.HEADER_SIZE + self.ENTRY_LENGTH * key
        if not self.HEADER_SIZE <= entry_start <= BLOCK_SIZE-self.ENTRY_LENGTH : 
            raise IndexError(
                f'index {key} is out of range: byte {entry_start} not valid\n'
                f'{entry_start} = {self.HEADER_SIZE} + {self.ENTRY_LENGTH} * {key}, '
                f'and {entry_start} is not within {self.HEADER_SIZE} and {BLOCK_SIZE-self.ENTRY_LENGTH}'
            )
        data_page_id, free_space = val

        self.raw[entry_start:entry_start+4] = data_page_id.to_bytes(**INTCONFIG, length=4)
        self.raw[entry_start+4:entry_start+6] = free_space.to_bytes(**INTCONFIG, length=2)
    
        self.modified = True

    def append(self, data_page_id:int, free_space:int) -> int:
        try :
            self[self.entry_count] = (data_page_id, free_space)
            self.entry_count += 1
            return self.entry_count - 1
        except IndexError :
            raise PageFullException()

    def iter_pages(self):
        for i in range(self.entry_count) :
            yield self[i]

@dataclass
class HeapDatastore:

    file: Landlord.RentedFile

    def initialize(self):
        first_directory = DirectoryPage()
        first_directory.initialize(0)

        self.file.write_page(0, first_directory.raw)


    def add_record(self, record:bytes):
        self.add_records([record])

    def add_records(self, records_iterable:Iterable[bytes]):

        def check_record(r):
            if len(r) > SlottedPage.MAX_RECORD_SIZE :
                raise TooBigException(f"attempted to insert record longer than {SlottedPage.MAX_RECORD_SIZE}")
            return r
        
        records = iter(records_iterable)
        records = map(check_record, records)
        
        if self.file.file.size_blocks() == 0 :
            self.initialize()

        try :
            record = next(records)
        except StopIteration :
            return

        last_directory_idx:int = 0
        directory_idx: int | None = 0
        try :
            while directory_idx is not None :
                last_directory_idx = directory_idx

                # fill all the existing pages in this directory
                with self.file.lease_directory_page(directory_idx) as directory :

                    j: int = 0
                    while j < DirectoryPage.MAX_ENTRIES :

                        # we need to make a new page
                        if j >= directory.entry_count :
                            n = self.file.file.size_blocks()
                            
                            with self.file.lease_slotted_page(n) as new_data_page:
                                new_data_page.initialize(n)
                            
                            directory.append(n, new_data_page.free_space)
                            
                        page_idx, free_space = directory[j]

                        if free_space < SlottedPage.required_space(record) : 
                            j += 1
                            continue
                        
                        with self.file.lease_slotted_page(page_idx) as data_page :

                            while data_page.free_space >= SlottedPage.required_space(record) :
                                data_page.add_record(record)
                                # print(f"inserted {record}") 
                                record = next(records)
                    
                            directory[j] = (page_idx, data_page.free_space)    

                        j += 1
                                                        
                    directory_idx = directory.next_dir_page

                # we need to make a new directory
                if directory_idx is None :

                    with self.file.lease_directory_page(last_directory_idx) as last_directory :
                        
                        n = self.file.file.size_blocks()

                        with self.file.lease_directory_page(n) as new_directory :
                            new_directory.initialize(n)
                            last_directory.next_dir_page = n
            
                        directory_idx = n

        except StopIteration:
            return

        else :
            raise IOError(f"Failed to insert all rows into {self.file.name}")

    def iter_records(self) -> Generator[bytes]:
        if self.file.file.size_blocks() == 0 :
            yield from []
            return

        directory_idx: int | None = 0
        while directory_idx is not None :

            with self.file.lease_page(directory_idx) as directory :
                directory = DirectoryPage(directory)

                for page_idx, free_space in directory.iter_pages() :
                    with self.file.lease_page(page_idx) as data_page :
                        data_page = SlottedPage(data_page)

                        yield from data_page.iter_records()
                
                directory_idx = directory.next_dir_page

    def prettyprint(self):

        n = self.file.file.size_blocks()

        pages = ['unidentified'] * n

        directory_idx: int | None = 0
        while directory_idx is not None :

            with self.file.lease_page(directory_idx) as directory :
                directory = DirectoryPage(directory)

                pages[directory_idx] = f"Directory page (next: {directory.next_dir_page})\n"
                pages[directory_idx] += '\n'.join(list(f"-> {data_id} (free space: {free_space})" for data_id, free_space in directory.iter_pages()))

                for page_idx, free_space in directory.iter_pages() :
                    with self.file.lease_page(page_idx) as data_page :
                        data_page = SlottedPage(data_page)

                        pages[page_idx] = f'Data page\n'
                        pages[page_idx] += '\n'.join(list(x.decode('utf-8', 'ignore') for x in data_page.iter_records()))
                
                directory_idx = directory.next_dir_page
        print('\n')
        print('\n\n'.join(f'page {i}:\n{page}' for i, page in enumerate(pages)))

@dataclass
class LinearDatastore:
    file: Landlord.RentedFile

    def ovewrite_records(self, records_iterable:Iterable[bytes]):

        def check_record(r):
            if len(r) > SlottedPage.MAX_RECORD_SIZE :
                raise TooBigException(f"attempted to insert record longer than {SlottedPage.MAX_RECORD_SIZE}")
            return r
        
        records = iter(records_iterable)
        records = map(check_record, records)
        
        try :
            record = next(records)
        except StopIteration :
            return

        page_idx: int = 0
        try :
            while True :
                with self.file.lease_slotted_page(page_idx) as page:
                    page.initialize(page_idx)
                    try :
                        while True:
                            page.add_record(record)
                            record = next(records)
                    except PageFullException :
                        page_idx += 1

        except StopIteration:
            with self.file.lease_slotted_page(0) as page :
                # page_id not meant to store this information but we need to know the number of pages when reading
                # page_idx is the id of the last page with anything in it
                page.page_id = page_idx
            
            return

    def iter_records(self) -> Generator[bytes]:
        if self.file.file.size_blocks() == 0 :
            yield from []
            return

        with self.file.lease_slotted_page(0) as page :
            highest_page = page.page_id

        for page_idx in range(highest_page+1) :
            with self.file.lease_slotted_page(page_idx) as page :
                yield from page.iter_records()
        


class Database:

    def get_table_by_name(self, name:str) -> Table | None:
        raise NotImplementedError()

    def read_rows_from_table(self, name:str, schema: list[Table.ColDef]) -> Generator[tuple]:
        raise NotImplementedError()

    def write_rows_to_table(self, name:str, rows:Iterable[tuple], schema: list[Table.ColDef]):
        raise NotImplementedError()

    def create_table(self, table:Table):
        raise NotImplementedError()
    
    def make_temporary_store(self, rows: Iterable[tuple], schema:list[Table.ColDef]) -> TemporaryStore:
        raise NotImplementedError()
        
    class TemporaryStore:
        schema: list[Table.ColDef]

        def retrieve_rows(self) -> Generator[tuple]:
            raise NotImplementedError()

        def deallocate(self):
            raise NotImplementedError()

        def __delete__(self, instance):
            self.deallocate()

class FilesystemDatabase(Database):

    landlord: Landlord 

    def __init__(self, fs:Filesystem) -> None:
        self.landlord = Landlord(fs)

        with self.landlord.lease_file('catalog') as catalog :
            catalog = HeapDatastore(catalog)
            catalog.initialize()

    def add_records(self, filename:str, records:Iterable[bytes]):
        with self.landlord.lease_file(filename) as file :
            heap = HeapDatastore(file)
            heap.add_records(records)

    def read_records(self, filename:str) -> Generator[bytes]:
        with self.landlord.lease_file(filename) as file :
            heap = HeapDatastore(file)
            yield from heap.iter_records()

    def write_rows_to_table(self, name:str, rows:Iterable[tuple], schema: list[Table.ColDef]):
        serializer = self.get_tuple_serializer(schema)
        self.add_records(
            name,
            map(serializer, rows)
        )

    def read_rows_from_table(self, name: str, schema: list[Table.ColDef]) -> Generator[tuple, None, None]:
        deserializer = self.get_tuple_deserializer(schema)
        yield from map(deserializer, self.read_records(name))

    def create_table(self, table: Table):
        if table.name == 'catalog' : raise TypeError('catalog is a protected table name')

        existing_table = self.get_table_by_name(table.name)
        if existing_table is not None : 
            raise TypeError(f'Table already exists: {table.name}')

        schema_record = self.serialize_table(table)

        with self.landlord.lease_file('catalog') as catalog:
            catalog = HeapDatastore(catalog)
            catalog.add_record(schema_record)

        with self.landlord.lease_file(table.name) as f:
            HeapDatastore(f).initialize()

    MAX_TABLE_NAME = 64
    @staticmethod
    def serialize_table(table:Table):
        out = str()
        if len(table.name) > FilesystemDatabase.MAX_TABLE_NAME :
            raise TypeError(f"table name cannot be longer than {FilesystemDatabase.MAX_TABLE_NAME}")
        
        out += "CREATE TABLE "
        out += table.name
        out += " ("
        for col in table.schema :
            out += col.name
            out += " "
            if col.type == int :
                out += "NUM "
            elif isinstance(col.type, tuple) :
                out += f"VARCHAR({col.type[1]}) "
            else:
                raise TypeError(f"not a serializable column type in table definition: {table.name}.{col.name} : {col.type}")
        out += ");"

        if len(out) > SlottedPage.MAX_RECORD_SIZE : 
            raise TypeError(f"serialized table cannot be longer than {SlottedPage.MAX_RECORD_SIZE}")

        return bytes(out, encoding='utf-8')

    @staticmethod
    def deserialize_table(bytes:bytes):
        s = str(bytes, encoding="utf-8")

        tokens = list(tokenizer(s))
        r = Recognizer(document=tokens, real_string_input=s, grammar=sql_grammar)
        r.earley_recognize()
    
        p = Parser(items=r.state_sets, document=tokens)
        parsetree = p.create_tree()

        ast = SqlTreeReducer.ast(parsetree)

        assert isinstance(ast, SQL.CreateTable)
        return ast.table

    @staticmethod
    def get_tuple_deserializer(schema:list[Table.ColDef]) -> Callable[[bytes], tuple]:

        immutable_schema:tuple[type[int]|type[str], ...] = tuple(
            int if c.type is int else str for c in schema
        )

        def deserializer(record:bytes):
            i = 0
            out:list[int|str] = []
            for t in immutable_schema :
                # if i >= len(record): raise IOError
                if t is int:
                    out.append(int.from_bytes(record[i:i+4], **INTCONFIG))
                    i += 4
                elif t is str:
                    n = int.from_bytes(record[i:i+2], **INTCONFIG)
                    i += 2
                    s = str(record[i:i+n], encoding="utf-8")
                    i += n
                    out.append(s)
            
            return tuple(out)
            
        return deserializer

    @staticmethod
    def get_tuple_serializer(schema:list[Table.ColDef]) -> Callable[[tuple[int|str,...]], bytes]:

        immutable_schema:tuple[type[int]|type[str], ...] = tuple(
            int if c.type is int else str for c in schema
        )

        def serializer(tup:tuple[int|str,...]):
            out = bytes().join(
                int.to_bytes(x, **INTCONFIG, length=4) if t is int else int.to_bytes(len(x), **INTCONFIG, length=2)+bytes(x, encoding="utf-8") # type:ignore
                for t, x in zip(immutable_schema, tup)
            )
            return out
            
        return serializer

    def get_table_by_name(self, name:str) -> Table | None:
        if name == 'catalog' : return None
        with self.landlord.lease_file('catalog') as catalog :
            catalog = HeapDatastore(catalog)
            for tabledef in catalog.iter_records() :
                try :
                    table = self.deserialize_table(tabledef)
                    if table.name == name : return table
                except BaseException as e :
                    print(f'possibly corrupted table: {tabledef}, {e}')
        
        return None

    @staticmethod
    def random_filename() -> str:
        import secrets
        return "tempfile_" + secrets.token_hex(16)
    
    def get_random_tempfile(self):
        while True:
            try:
                file = self.landlord.lease_file_unsafe(FilesystemDatabase.random_filename(), exclusive=True)
                return file
            except FileExistsError:
                pass
    
    def make_temporary_store(self, rows: Iterable[tuple], schema:list[Table.ColDef]) -> TemporaryFile:
        
        file = self.get_random_tempfile()
        
        store = LinearDatastore(file)

        serializer = self.get_tuple_serializer(schema)
        store.ovewrite_records(map(serializer, rows))
        
        return self.TemporaryFile(store, self.get_tuple_deserializer(schema))

    @dataclass
    class TemporaryFile(Database.TemporaryStore):
        store: LinearDatastore
        deserializer: Callable[[bytes], tuple] #weird upvalue stuff, gross
        deallocated: bool = False

        def retrieve_rows(self) -> Generator[tuple, None, None]:
            yield from map(self.deserializer, self.store.iter_records())

        def deallocate(self):
            if not self.deallocated : 
                self.store.file.remove()
                self.deallocated = True

        def __delete__(self, instance):
            self.deallocate()


@dataclass
class MockDatabaseSchemaOnly(Database):
    mock_schema: list[Table]

    @staticmethod
    def from_tables(**schema: list[tuple[str, t_type]]) -> MockDatabaseSchemaOnly:

        for tablename, coldefs in schema.items() :
            for name, type in coldefs: 
                assert type == int or (isinstance(type, tuple) and type[0] == "varchar"), "bad types in mock database"

        return MockDatabaseSchemaOnly([
            Table(
                tablename,
                [Table.ColDef(*t) for t in coldefs]
            )
            for tablename, coldefs in schema.items()
        ])

    def get_table_by_name(self, name:str) -> Table | None:        
        return next((x for x in self.mock_schema if x.name == name), None)

    def create_table(self, table: Table):
        if self.get_table_by_name(table.name) : raise TypeError(f"fable {table} already exists")

    def read_rows_from_table(self, name: str, schema: list[Table.ColDef]) -> Generator[tuple, None, None]:
        table = self.get_table_by_name(name) 
        if not table : raise TypeError()
        assert len(schema) == len(table.schema)
        yield from []

    def write_rows_to_table(self, name: str, rows: Iterable[tuple], schema: list[Table.ColDef]):
        table = self.get_table_by_name(name) 
        if not table : raise TypeError()
        assert len(schema) == len(table.schema)
        for row in rows:
            assert len(row) == len(schema)
        return

    #TODO temporary store?

class SQLContext:

    tables:ContextVar[list[Table]] = ContextVar('sql_context_tables', default=[])
    
    aggregated_attributes:ContextVar[list[SQL.Attribute]] = ContextVar('sql_aggregate_attributes', default=[])
    in_aggregate_query:ContextVar[bool] = ContextVar('sql_in_aggregate_function', default=False)
    in_aggregate_function:ContextVar[bool] = ContextVar('sql_in_aggregate_function', default=False)

    @contextmanager
    @staticmethod
    def tables_in_scope(*tables: Table):
        with SQLContext.tables.set(SQLContext.tables.get() + list(tables)) :
            yield

class ExpressionContext:

    current_tuple: ContextVar[tuple | None] = ContextVar('expression_current_tuple', default=None)
    current_schema: ContextVar[list[Table.ColDef] | None] = ContextVar('expression_current_schema', default=None)

    @staticmethod
    def get_tuple() :
        tup = ExpressionContext.current_tuple.get()
        assert tup is not None, tup
        return tup
    
    @staticmethod
    def get_schema() :
        schema = ExpressionContext.current_schema.get()
        assert schema
        return schema

class ExecutionContext:
    cur_database: ContextVar[Database | None] = ContextVar('current_database', default=None)

    memory_budget_tuples: ContextVar[int] = ContextVar('execution_memory_budget', default=100)

    @staticmethod
    def database() -> Database:
        db = ExecutionContext.cur_database.get()
        if db: return db
        raise ValueError("no database in context")

class Logging:

    @dataclass
    class FilesystemUsageTrace:
        page_reads: int = 0
        page_writes: int = 0

    filesystem_owner: ContextVar[FilesystemUsageTrace | None] = ContextVar('logging_page_read_hook', default=None)

    @staticmethod
    def emit_page_read():
        owner = Logging.filesystem_owner.get()
        if owner : owner.page_reads += 1

    @staticmethod
    def emit_page_write():
        owner = Logging.filesystem_owner.get()
        if owner : owner.page_writes += 1

    @staticmethod
    @contextmanager
    def attribute_io(owner: FilesystemUsageTrace):
        with Logging.filesystem_owner.set(owner) :
            yield
    
class Expr:

    class ExpressionBase:
        def children(self) -> tuple[Expr.ExpressionBase, ...] :
            raise NotImplementedError(self.__class__.__name__)
        def bake_indices(self):
            for c in self.children():
                c.bake_indices()
        def aggregate_step(self):
            for c in self.children():
                c.aggregate_step()
        def eval(self, *a, **kwa) -> int | float | str | bool:
            raise NotImplementedError(self.__class__.__name__)

    class ScalarExpression(ExpressionBase):
        def eval(self, *a, **kwa) -> int | float | str:
            raise NotImplementedError(self.__class__.__name__)
        def typecheck(self) -> type[int]|type[float]|type[str]|t_varchar:
            raise NotImplementedError(self.__class__.__name__)

    class BooleanExpression(ExpressionBase):
        def eval(self, *a, **kwa) -> bool:
            raise NotImplementedError(self.__class__.__name__)
        def typecheck(self) -> type[bool]:
            raise NotImplementedError(self.__class__.__name__)
        def selectivity(self) -> float:
            pass

    @dataclass
    class Booleanify(BooleanExpression):
        operand: SQL.Attribute
        def children(self):  return (self.operand,)

        def eval(self, *a, **kwa) -> bool:
            return bool(self.operand.eval())
        def typecheck(self) -> type[bool]:
            raise NotImplementedError()
        def selectivity(self) -> float:
            pass



    @dataclass
    class BinaryScalarExpression(ScalarExpression):
        left:Expr.ScalarExpression
        right:Expr.ScalarExpression

        def children(self): return (self.left, self.right)

        verb:str = ''
        def operation(self, x, y) -> int | float | str : raise NotImplementedError()

        def eval(self, *a, **kwa) -> int | float | str:
            left = self.left.eval(*a, **kwa)
            right = self.right.eval(*a, **kwa)
                        
            return self.operation(
                self.left.eval(*a, **kwa),
                self.right.eval(*a, **kwa)
            )

        def typecheck(self) -> type[int]|type[float]|type[str]|t_varchar:
            left = self.left.typecheck()
            right = self.right.typecheck()

            if left in [int, float] and right in [int, float] :
                return float
            if left == int and right == int :
                return int
            raise TypeError(f"cannot {self.verb} {left} and {right}")

    class Add(BinaryScalarExpression):
        operation = lambda self, x, y : x+y
        verb = 'add'
        def typecheck(self):
            left = self.left.typecheck()
            right = self.right.typecheck()

            if left in [int, float] and right in [int, float] :
                return float
            if left == int and right == int :
                return int
            if isinstance(left, tuple) and isinstance(right, tuple) :
                return ("varchar", left[1] + right[1])
            if stringy_t(left) and stringy_t(right) :
                return str

            raise TypeError(f"cannot {self.verb} {left} and {right}")
    class Subtract(BinaryScalarExpression):
        operation = lambda self, x, y : x-y
        verb = 'subtract'
    class Multiply(BinaryScalarExpression):
        operation = lambda self, x, y : x*y
        verb = 'multiply'
    class Divide(BinaryScalarExpression):
        operation = lambda self, x, y : x/y
        verb = 'divide'

    @dataclass
    class Unm(ScalarExpression):
        arg:Expr.ScalarExpression

        def children(self): return (self.arg,)

        def eval(self, *a, **kwa) -> int | float:
            arg = self.arg.eval(*a, **kwa)
            return -arg #type: ignore
        
        def typecheck(self):
            t = self.arg.typecheck()
            assert t in [int, float], f"cannot negate {t} (unary minus)"
            return t

    @dataclass
    class BinaryCondition(BooleanExpression):
        left: Expr.ScalarExpression
        right: Expr.ScalarExpression

        def children(self): return (self.left, self.right)

        def operation(self, x, y) -> bool: raise NotImplementedError()

        def eval(self, *a, **kwa) -> bool:
            left = self.left.eval(*a, **kwa)
            right = self.right.eval(*a, **kwa)
            return self.operation(
                left, right 
            )

        def typecheck(self):
            left = self.left.typecheck()
            right = self.right.typecheck()
            if left in [int, float] and right in [int, float] : return bool
            if stringy_t(left) and stringy_t(right) : return bool
            raise TypeError(f"cannot compare ({self.__class__.__name__}) {left} and {right}")
            
    class Eq(BinaryCondition):
        operation = lambda self, x, y : x == y
    class Less(BinaryCondition):
        operation = lambda self, x, y : x < y
    class Leq(BinaryCondition):
        operation = lambda self, x, y : x <= y

    @dataclass
    class BinaryBooleanExpression(BooleanExpression):
        def children(self): return (self.left, self.right)

        left: Expr.BooleanExpression
        right: Expr.BooleanExpression

        def operation(self, x, y) -> bool: raise NotImplementedError()

        def eval(self, *a, **kwa) -> bool:
            return self.operation(
                self.left.eval(*a, **kwa), self.right.eval(*a, **kwa)
            )
        def typecheck(self):
            left = self.left.typecheck()
            right = self.right.typecheck()
            assert left == right == bool, "how did this happen gerbert"
            return bool

    class And(BinaryBooleanExpression):
        operation = lambda self, x, y : x and y
    class Or(BinaryBooleanExpression):
        operation = lambda self, x, y : x or y

    @dataclass
    class Not(BooleanExpression):
        operand: Expr.BooleanExpression

        def children(self): return (self.operand,)

        def eval(self, *a, **kwa) -> bool:
            return not self.operand.eval(*a, **kwa)
        def typecheck(self):
            t = self.operand.typecheck()
            assert t == bool, "how did this happen gerbert"
            return bool
    
    @dataclass
    class ScalarLiteral(ScalarExpression):
        val: str | float | int
        sqltype: type[int] | type[float] | type[str] | t_varchar

        def children(self): return tuple()

        def eval(self, *a, **kwa) -> int | float | str:
            return self.val
        
        def typecheck(self):
            if not sql_isinstance(self.val, self.sqltype) : 
                raise TypeError(f"could not be converted to {self.sqltype.__class__.__name__}: {self.val}")
            return self.sqltype

    @dataclass
    class BooleanLiteral(BooleanExpression):
        val: bool
        def children(self): return tuple()

        def eval(self, *a, **kwa) -> bool:
            return self.val
        
        def typecheck(self):
            assert isinstance(self.val, bool)
            return bool

    @dataclass
    class AggregateFunction(ScalarExpression):
        operand: Expr.ScalarExpression
        
        def children(self) -> tuple[Expr.ScalarExpression, ...]: return (self.operand,)

        def eval(self) -> int | float | str | None: # type: ignore none
            raise NotImplementedError()

        def aggregate_step(self) -> None:
            raise NotImplementedError()
        
        def typecheck(self) -> Any:
            if SQLContext.in_aggregate_function.get() :
                raise TypeError(f"cannot use nested aggregation ({self.__class__.__name__.upper()})")
            return None
        
    class Max(AggregateFunction):
        operand: Expr.ScalarExpression
        def typecheck(self):
            super().typecheck()
            with SQLContext.in_aggregate_function.set(True):
                t = self.operand.typecheck()
                if not ( t in [int, float] or stringy_t(t) ) :
                    raise TypeError('can only only use min/max on numeric types and strings')
                return t

        max: int|float|str|None = None
        def eval(self):
            m = self.max
            self.max = None
            return m if m is not None else 'undefined'
        def aggregate_step(self):
            value = self.operand.eval()
            if self.max is None : 
                self.max = value
            else:
                self.max = max(value, self.max)
        
    class Min(AggregateFunction):
        operand: Expr.ScalarExpression
        def typecheck(self):
            super().typecheck()
            with SQLContext.in_aggregate_function.set(True):
                t = self.operand.typecheck()
                if not ( t in [int, float] or stringy_t(t) ) :
                        raise TypeError('can only only use min/max on numeric types and strings')
                return t

        min: int|float|str|None = None
        def eval(self):
            m = self.min
            self.min = None
            return m if m is not None else 'undefined'
        def aggregate_step(self):
            value = self.operand.eval()
            if self.min is None : 
                self.min = value
            else:
                self.min = min(value, self.min)

    class Avg(AggregateFunction):
        operand: Expr.ScalarExpression
        def typecheck(self):
            super().typecheck()
            with SQLContext.in_aggregate_function.set(True):
                t = self.operand.typecheck()
                if not t in [int, float] :
                    raise TypeError('can only only use AVG on numeric types')
                return float

        n: int = 0
        total: int | float = 0
        def eval(self):
            if self.total is None : 
                self.n = 0
                return 'undefined'

            avg = self.total / self.n
            self.total = 0
            self.n = 0
            return avg
        def aggregate_step(self) -> None:
            value = self.operand.eval()
            self.n += 1
            print(self.operand)
            print(ExpressionContext.get_tuple())
            self.total += value #type: ignore

    @dataclass
    class Count(AggregateFunction):
        operand: Expr.BooleanExpression | Expr.ScalarExpression | Literal['*'] #type: ignore

        def children(self):
            if self.operand == '*' : return tuple()
            return super().children()
        
        def typecheck(self):
            super().typecheck()
            with SQLContext.in_aggregate_function.set(True):
                if self.operand == '*' : return int
                self.operand.typecheck()
                return int

        n: int = 0
        
        def eval(self):
            n = self.n
            self.n = 0
            return n
        def aggregate_step(self) -> None:
            if self.operand == '*':
                self.n += 1
            else :
                value = self.operand.eval()
                if bool(value) : self.n += 1

class SQL:

    @dataclass
    class SQLNode:
        def typecheck(self) -> Any:
            raise NotImplementedError()

        def create_action(self) -> RelationalAlgebra.Action :
            raise NotImplementedError(self.__class__.__name__)
        # def create_relational_guy(self) -> RelationalAlgebra.RelationalGuy:
        #     raise NotImplementedError(self.__class__.__name__)

    @dataclass
    class ChainStatements(SQLNode):

        statements: list[SQL.SQLNode]

        def typecheck(self):
            for statement in self.statements[:-1] :
                statement.typecheck()
            return self.statements[-1].typecheck()

        def create_action(self) -> RelationalAlgebra.Action:
            return RelationalAlgebra.ReturnLast([x.create_action() for x in self.statements]) 

    class Query(SQLNode):
        def typecheck(self) -> list[Table.ColDef] | Table:
            raise NotImplementedError()
        
        def create_action(self) -> RelationalAlgebra.Action:
            return self.create_relational_guy()
        
        def create_relational_guy(self) -> RelationalAlgebra.RelationalGuy:
            raise NotImplementedError(self.__class__.__name__)
    
    @dataclass
    class Select(Query):
        items: list[Item | SQL.Attribute] | Literal['*']
        distinct: bool = False
        from_table: SQL.TableName | SQL.Subquery | None = None
        from_joins: list[SQL.Join | SQL.CommaJoin] | None = None
        where: Expr.BooleanExpression | None = None
        group_attributes: list[SQL.Attribute] | None = None
        having: Expr.BooleanExpression | None = None
        order_by: list[OrderByItem] | None = None
        limit: int | None = None
        aggregated: bool = False

        typecheck_result:TypecheckResult|None = None

        @dataclass
        class TypecheckResult:
            out_cols: list[Table.ColDef]
            tables_in_context: list[Table]
            real_items: list[SQL.Select.Item | SQL.Attribute]

            order_by_typechecks: list[type[int] | type[float] | type[str] | t_varchar]
            groupby_attribute_typechecks: list[type[int] | type[float] | type[str] | t_varchar]

        @dataclass
        class OrderByItem:
            expr: Expr.ScalarExpression
            order: Literal['ASC'] | Literal['DESC'] = 'ASC'

        
        @dataclass
        class Item:
            value: Expr.ScalarExpression
            rename: str | None = None
            def typecheck(self) -> Table.ColDef:
                if isinstance(self.value, SQL.Attribute) :
                    return Table.ColDef(self.rename or self.value.col, self.value.typecheck())
                if self.rename is None :
                    raise TypeError("complex expressions in SELECT must be given a name")
                return Table.ColDef(self.rename, self.value.typecheck())

            @property
            def name(self): 
                if self.rename : return self.rename
                assert isinstance(self.value, SQL.Attribute)
                return self.value.col

        def typecheck(self) -> list[Table.ColDef]:
            
            self.aggregated = self.aggregated or self.group_attributes is not None
            if not self.aggregated :
                assert self.having is None, f"cannot use HAVING without a GROUP BY"

            if self.from_joins :
                assert self.from_table, "how...."

            tables_in_context: list[Table] = []
            if self.from_table :
                tables_in_context.append(self.from_table.typecheck())
            for join in self.from_joins or [] :
                if isinstance(join, SQL.CommaJoin):
                    joinee_table = join.compute_table(tables_in_context[-1])    
                elif isinstance(join, SQL.Join):
                    joinee_table = join.compute_table()
                else:
                    raise TypeError("")
                
                if any(t for t in tables_in_context if t.name == joinee_table.name) :
                    raise TypeError(f"table name not unique: {joinee_table.name}")
                tables_in_context.append(joinee_table)

            real_items:list[SQL.Select.Item|SQL.Attribute] = []
            order_by_typechecks = []
            groupby_attribute_typechecks = []
            with SQLContext.tables_in_scope(*tables_in_context) :
                if self.where : self.where.typecheck()

                groupby_attribute_typechecks = [a.typecheck() for a in self.group_attributes or []]

                for join in self.from_joins or [] :
                    join.typecheck()
                
                with SQLContext.aggregated_attributes.set(self.group_attributes or []) :
                    with SQLContext.in_aggregate_query.set(self.aggregated) :
                        out_cols:list[Table.ColDef] = []
                        def add_select_item(new_col:Table.ColDef):
                            ###### crazy important!!!!! output names are unique and unqualified!!!!!!!!!
                            if any(c for c in out_cols if c.name == new_col.name) :
                                raise TypeError(f"SELECT output contains ambiguous columns: {new_col.name}. Use AS to disambiguate")
                            out_cols.append(new_col)
                            
                        
                        if self.items == '*' :
                            for table in tables_in_context :
                                for col in table.schema :
                                    add_select_item(col)
                            real_items = [self.Item(SQL.Attribute(col.name)) for col in out_cols]

                        else:
                            for item in self.items :
                                if isinstance(item, self.Item) :
                                    add_select_item(item.typecheck())
                                elif isinstance(item, SQL.Attribute) :
                                    add_select_item(Table.ColDef(item.col, item.typecheck()))
                                else:
                                    raise TypeError("not a valid select item??", item)
                            real_items = [*self.items]

                        if self.order_by :
                            order_by_typechecks = [order_item.expr.typecheck() for order_item in self.order_by]

                        if self.having: 
                            self.having.typecheck()
                    
            self.typecheck_result = self.TypecheckResult(
                out_cols, 
                tables_in_context, 
                real_items, 
                order_by_typechecks,
                groupby_attribute_typechecks
            )
            return out_cols

        def create_relational_guy(self) -> RelationalAlgebra.RelationalGuy:
            assert self.typecheck_result, 'cannot make relational guy without typechecking first'

            relation: RelationalAlgebra.RelationalGuy | None = None

            if self.from_table :
                relation = self.from_table.create_relational_guy()

                for join in self.from_joins or [] :
                    if isinstance(join, SQL.CommaJoin) :
                        assert join.cols_in_common
                        relation = RelationalAlgebra.NaturalJoin(
                            left=relation,
                            right=join.joinee.create_relational_guy(),
                            shared_cols=join.cols_in_common
                        )
                    else :
                        relation = RelationalAlgebra.Select(
                            predicate=join.on,
                            operand=RelationalAlgebra.Cross(
                                left=relation,
                                right=join.joinee.create_relational_guy(),
                            )
                        )

            if not relation :
                relation = RelationalAlgebra.OneEmptyRow() #idk if this can even possibly happen

            if self.where:
                relation = RelationalAlgebra.Select(
                    operand=relation,
                    predicate=self.where
                )

            if self.aggregated :
                # create a temporary column the the predicate in HAVING
                # create temporary columns for everything in ORDER BY

                # this sucks this is awful spaghetti code and i should not be mutating state
                # but itsl ike oprobably idempotent........


                tmp_having:tuple[Expr.BooleanExpression, Table.ColDef] | None = None
                if self.having and not isinstance(self.having, SQL.Attribute):
                    tmpname = f' _temp_HAVING{id(self.having)}'
                    tmp_having = (
                        self.having,
                        Table.ColDef(tmpname, bool)
                    ) 
                    self.having = Expr.Booleanify(SQL.Attribute(tmpname))

                tmp_select:list[tuple[Expr.ScalarExpression, Table.ColDef]] = []
                assert len(self.typecheck_result.real_items) == len(self.typecheck_result.out_cols)
                for item, out_col in zip(self.typecheck_result.real_items, self.typecheck_result.out_cols) :
                    if isinstance(item, SQL.Attribute) : continue
                    if isinstance(item.value, SQL.Attribute) : continue

                    sqltype = out_col.type

                    tmpname = f' _temp_SELECT_{item.name}_{id(item)}'
                    tmp_select.append((
                        item.value,
                        Table.ColDef(tmpname, sqltype)
                    ))
                    item.value = SQL.Attribute(tmpname)

                tmp_orderby:list[tuple[Expr.ScalarExpression, Table.ColDef]] = []
                if self.order_by :
                    assert len(self.order_by) == len(self.typecheck_result.order_by_typechecks)
                    for item, sqltype in zip(self.order_by, self.typecheck_result.order_by_typechecks) :
                        if isinstance(item.expr, SQL.Attribute) : continue

                        tmpname = f' _temp_ORDERBY_{item.order}_{id(item)}'
                        tmp_orderby.append((
                            item.expr,
                            Table.ColDef(tmpname, sqltype)
                        ))
                        item.expr = SQL.Attribute(tmpname)

                relation = RelationalAlgebra.Aggregate(
                    operand=relation,
                    by=self.group_attributes or [],
                    select_items=tmp_select,
                    having=tmp_having,
                    orderby=tmp_orderby,
                )

                if self.having is not None :
                    relation = RelationalAlgebra.Select(
                        predicate=self.having,
                        operand=relation
                    )

                if self.order_by is not None:
                    relation = RelationalAlgebra.OrderBy(
                        order_items=self.order_by,
                        operand=relation
                    )

                if self.limit is not None:
                    relation = RelationalAlgebra.Limit(
                        n=self.limit,
                        operand=relation
                    )

                relation = RelationalAlgebra.ComputeProjectRename(
                    output=self.typecheck_result.real_items,
                    schema_cache=self.typecheck_result.out_cols,
                    operand=relation
                )

            else :

                if self.order_by is not None:
                    relation = RelationalAlgebra.OrderBy(
                        order_items=self.order_by,
                        operand=relation
                    )

                if self.limit is not None:
                    relation = RelationalAlgebra.Limit(
                        n=self.limit,
                        operand=relation
                    )

                relation = RelationalAlgebra.ComputeProjectRename(
                    output=self.typecheck_result.real_items,
                    schema_cache=self.typecheck_result.out_cols,
                    operand=relation
                )
            
            return relation
                
    
    @dataclass
    class Subquery(Query):
        query: SQL.Query
        rename: str

        def typecheck(self) -> Table:
            assert self.rename is not None
            #no correlated subqueries
            with SQLContext.tables.set([]) :
                child_result = self.query.typecheck()
                if isinstance(child_result, Table) : 
                    return Table(self.rename, child_result.schema)
                return Table(self.rename, child_result)
                
        @property
        def name(self) : 
            return self.rename

        def create_relational_guy(self) -> RelationalAlgebra.RelationalGuy:
            return RelationalAlgebra.RenameRelation(self.rename, self.query.create_relational_guy())
    
    @dataclass
    class Join(Query):
        joinee: SQL.Subquery | SQL.TableName
        opname: Literal["INNER"] | Literal["LEFT"] | Literal["CROSS"]
        on: Expr.BooleanExpression

        def compute_table(self):
            return self.joinee.typecheck()

        def typecheck(self):
            assert self.on.typecheck() == bool
            assert self.opname in ["INNER", "LEFT", "CROSS"], f"invalid join, {self.opname}"
            return []

        def create_relational_guy(self) -> RelationalAlgebra.RelationalGuy:
            raise NotImplementedError()

    # natural inner join
    @dataclass
    class CommaJoin(Query):
        joinee: SQL.Subquery | SQL.TableName
        cols_in_common: list[Table.ColDef] | None = None
        left_table_name:str | None = None

        # mutates state of columns in the left table
        def compute_table(self, left_table: Table) -> Table:
            self.left_table_name = left_table.name
            self.cols_in_common = []

            right_table = self.joinee.typecheck()
            left = dict((c.name, c) for c in left_table.schema)
            right = dict((c.name, c) for c in right_table.schema)

            key_overlap = set(left.keys()).intersection(right.keys())

            if len(key_overlap) == 0 :
                raise TypeError(f"comma join failed on {self.joinee.name}, no shared column names")

            for shared_colname in key_overlap :
                resultant_type = are_types_compatible(left[shared_colname].type, right[shared_colname].type)
                if not resultant_type:
                    # TODO give the user a warning?
                    continue
                self.cols_in_common.append(Table.ColDef(shared_colname, resultant_type))
                left[shared_colname].hidden = True
                right[shared_colname].type = resultant_type
            
            return right_table

        def typecheck(self):
            return []

    @dataclass
    class Insert(SQLNode):
        into: str
        data: list[list[Expr.ScalarExpression]]

        cols: list[str] | None = None
        
        into_table: Table | None = None

        # table.schema index -> given data index
        permutation: list[int] | None = None
        
        def typecheck(self) -> None:
            db = ExecutionContext.database()
            table = db.get_table_by_name(self.into)
            self.into_table = table
            if not table :
                raise TypeError(f"table does not exist: {self.into}")

            if self.cols :
                self.permutation = [None] * len(table.schema) #type: ignore
                assert self.permutation is not None
                
                seen_names = set()
                for input_idx, col in enumerate(self.cols) :
                    if col in seen_names :
                        raise TypeError(f"duplicate name in INSERT clause: {col}")
                    seen_names.add(col)

                    schema_idx, matching_col = next(((i, c) for i, c in enumerate(table.schema) if c.name == col), (None, None))
                    if matching_col is None or schema_idx is None :
                        raise TypeError(f"inserted column {col} does not exist in {self.into}")
                    self.permutation[schema_idx] = input_idx

                if len(self.cols) < len(table.schema) :
                    raise TypeError(f"inserting into {self.into}, missing some columns: {set(c.name for c in table.schema).difference(set(self.cols))}")
            
            for row in self.data:
                if len(row) != len(table.schema) : 
                    raise TypeError(f"wrong number of elements in tuple {row}, got {len(row)} elements but was expecting {len(table.schema)} elements in {self.into}")
                
                for i, coldef in enumerate(table.schema):
                    item = row[self.permutation[i]] if self.permutation is not None else row[i]
                    item_type = item.typecheck()
                    
                    if not are_types_compatible(item_type, coldef.type) :
                        # TODO pretty print coldef.type
                        raise TypeError(f"type mismatch, {item} is not {coldef.type}")
                    
                    if isinstance(item, Expr.ScalarLiteral) and isinstance(item_type, tuple) and isinstance(coldef.type, tuple) :
                        if item_type[1] > coldef.type[1] :
                            raise TypeError(f'string exceeds the size limit of VARCHAR({coldef.type[1]}): "{item.val}" ')
        
        def create_action(self) -> RelationalAlgebra.Action:
            assert self.into_table, 'sql statement needs to be typechecked before creating an action'
            return RelationalAlgebra.Wrap(Executor.InsertInto(self.into_table, self.data))
                
            
    @dataclass
    class CreateTable(SQLNode):
        tablename: str
        coldefs: list[Table.ColDef]

        def typecheck(self) -> Any:
            db = ExecutionContext.database()
            existing_table = db.get_table_by_name(self.tablename)
            if existing_table :
                raise TypeError(f"table already exists: {self.tablename}")

            seen_names = set()
            for col in self.coldefs :
                if col.name in seen_names :
                    raise TypeError(f"duplicate name in table definition: {self.tablename}.{col.name}")
                seen_names.add(col.name)

            return None

        @property
        def table(self):
            return Table(self.tablename, self.coldefs)

        def create_action(self) -> RelationalAlgebra.Action:
            return RelationalAlgebra.Wrap(Executor.CreateTable(Table(self.tablename, self.coldefs)))
        
    @dataclass
    class Attribute(Expr.ScalarExpression):
        col: str
        table: str | None = None

        def children(self): return tuple()

        baked_index: int | None = None

        def is_in_groupby(self):
            if self.table :
                return any(x for x in SQLContext.aggregated_attributes.get() if x.table == self.table and x.col == self.col)
            else:
                return any(x for x in SQLContext.aggregated_attributes.get() if x.col == self.col)

        def bake_indices(self):
            schema = ExpressionContext.get_schema()

            try :
                index, coldef = self.resolve_anonymous(schema)
            except StopIteration as e:
                raise TypeError(f"could not find '{self.table}'.'{self.col}' in this context: {schema}") from e

            self.baked_index = index

        def eval(self):
            assert self.baked_index is not None, self.anonymous_name
            try :
                print('attribute eval')
                print(ExpressionContext.get_tuple())
                print(self.baked_index)
                print(ExpressionContext.get_tuple()[self.baked_index])
                return ExpressionContext.get_tuple()[self.baked_index]
            except IndexError as e:
                raise IndexError(ExpressionContext.get_tuple(), self.baked_index) from e
        def is_aggregation_valid(self:SQL.Attribute):
            return SQLContext.in_aggregate_function.get() ^ SQLContext.in_aggregate_query.get() ^ self.is_in_groupby()
            
        def resolve_all(self:SQL.Attribute, tables:list[Table], check_hidden=False) -> Generator[tuple[Table, Table.ColDef]]:
            for table in tables :
                if self.table and table.name != self.table : continue
                for col in table.schema :
                    if col.hidden and not check_hidden : continue
                    if col.name == self.col :
                        yield (table, col)

        def resolve(self:SQL.Attribute, tables:list[Table]) -> tuple[Table, Table.ColDef]:
            resolutions = list(self.resolve_all(tables))

            if len(resolutions) == 0 :
                resolutions = list(self.resolve_all(tables, check_hidden=True))

            if len(resolutions) == 1 : return resolutions[0]
            if len(resolutions) == 0 : 
                available_attributes: list[str] = [
                    f"{table.name}.{col.name}"
                    for table in tables
                    for col in table.schema
                ]
                raise TypeError(f"'{self.anonymous_name}' could not be found in this context (available: {available_attributes})")
            raise TypeError(f"'{self.anonymous_name}' is ambiguous in this context ({', '.join(f"{table.name}.{col.name}" for table,col in resolutions)})")
        
        @property
        def anonymous_name(self):
            if self.table: 
                return f'{self.table}.{self.col}'
            return self.col
        
        def resolve_anonymous(self, cols:list[Table.ColDef]) -> tuple[int, Table.ColDef]:
            assert '.' not in self.col

            if self.table:
                fully_qualified_match = next(((i, c) for (i, c) in enumerate(cols) if c.name == self.anonymous_name), None)
                if fully_qualified_match:
                    return fully_qualified_match
            return next((i, c) for (i, c) in enumerate(cols) if c.name.split('.')[-1] == self.col) 

        def typecheck(self):
            table, col = self.resolve(SQLContext.tables.get())
            self.table = table.name

            if self.is_aggregation_valid() :

                if not SQLContext.in_aggregate_query.get() :
                    raise TypeError(f"cannot aggregate {self.col} when not in an aggregate query. use SELECT ... AGGREGATE FROM, or SELECT ... GROUP BY")

                if SQLContext.in_aggregate_function.get() :
                    raise TypeError(f"cannot access aggregated field {self.col} inside an aggregate function")
                else:
                    raise TypeError(f"cannot access field {self.col} outside an aggregate function, did you mean to put {self.col} in GROUP BY?")

            return col.type

    
    @dataclass
    class TableName(Query):
        original_name: str
        table: Table | None = None
        rename: str | None = None
        def typecheck(self) -> Table:

            db = ExecutionContext.database()
            self.table = db.get_table_by_name(self.original_name)
            if not self.table:
                raise TypeError(f"table {self.original_name} does not exist")
            return Table(self.rename or self.table.name, self.table.schema)
            
        @property
        def name(self) -> str: return self.rename or self.original_name 

        def create_relational_guy(self) -> RelationalAlgebra.RelationalGuy:
            assert self.table
            return RelationalAlgebra.ScanTable(self.table, self.original_name)

    @dataclass
    class SetOperator(Query):
        left: SQL.Select
        right: SQL.Select | SQL.SetOperator
        operator: Literal['UNION'] | Literal['UNION ALL'] | Literal['INTERSECT'] | Literal['EXCEPT']

        shared_cols: list[Table.ColDef] | None = None

        def check_schemas_compatible(self, left:list[Table.ColDef], right:list[Table.ColDef]):
            left_nameset = set(c.name for c in left)
            right_nameset = set(c.name for c in left)

            shared_names = left_nameset.intersection(right_nameset)

            if len(shared_names) == 0 :
                raise TypeError(f"cannot {self.operator}, no column names in common")

            shared_cols:list[Table.ColDef] = []

            for n in shared_names :
                left_col = next(c for c in left if c.name == n)
                right_col = next(c for c in right if c.name == n)

                resultant_type = are_types_compatible(left_col.type, right_col.type)
                if resultant_type :
                    shared_cols.append(Table.ColDef(n, resultant_type))

            if len(shared_cols) == 0 :
                raise TypeError(f"cannot {self.operator}, columns do not have compatible types: f{shared_names}")

            self.shared_cols = shared_cols
            return shared_cols

        def typecheck(self) -> list[Table.ColDef]:
            left = self.left.typecheck()
            right = self.right.typecheck()
            assert self.operator in ['UNION', 'UNION ALL', 'INTERSECT', 'EXCEPT']

            return self.check_schemas_compatible(left, right)
            



class RelationalAlgebra:

    class Action:
        def to_executable(self) -> Executor.Executable :
            raise NotImplementedError()
    
    @dataclass
    class ReturnLast(Action):
        statements: list[RelationalAlgebra.Action]

        def to_executable(self) -> Executor.Executable:
            return Executor.ReturnLast(
                [s.to_executable() for s in self.statements]
            )

    @dataclass
    class Wrap(Action):
        executable: Executor.Executable
        def to_executable(self):
            return self.executable

    class RelationalGuy(Action):
        def __hash__(self):
            return hash(repr(self))

        def schema(self) -> list[Table.ColDef]:
            raise NotImplementedError()

        def to_iterator(self) -> Executor.TupleIterator :
            raise NotImplementedError(self.__class__.__name__)

        def to_executable(self) -> Executor.Executable:
            return Executor.Query(self.to_iterator())

    @dataclass
    class ScanTable(RelationalGuy):
        table: Table
        original_name: str

        def schema(self):
            return self.table.anonymous_coldefs()
        def to_iterator(self) -> Executor.TupleIterator:
            return Executor.Scan(self.original_name, self.table.schema)

    @dataclass
    class OneEmptyRow(RelationalGuy):
        def schema(self):
            return []
        def to_iterator(self):
            return Executor.OneEmptyRow()

    @dataclass
    class Select(RelationalGuy):
        predicate: Expr.BooleanExpression
        operand: RelationalAlgebra.RelationalGuy
        def schema(self):
            return self.operand.schema()
        def to_iterator(self) -> Executor.TupleIterator:
            schema = self.schema()
            with ExpressionContext.current_schema.set(self.operand.schema()):
                self.predicate.bake_indices()
            return Executor.Select(self.predicate, self.operand.to_iterator())

    @dataclass
    class ComputeProjectRename(RelationalGuy):
        output: list[SQL.Select.Item | SQL.Attribute]
        schema_cache: list[Table.ColDef]
        operand: RelationalAlgebra.RelationalGuy
        def schema(self):
            child_schema = self.operand.schema()
            assert len(child_schema) == len(self.schema_cache)
            return self.schema_cache
        
        def to_iterator(self) -> Executor.TupleIterator:
            scalars = [x.value if isinstance(x, SQL.Select.Item) else x for x in self.output] 

            with ExpressionContext.current_schema.set(self.operand.schema()):
                for s in scalars: s.bake_indices()

            return Executor.ProjectCompute(
                scalars,
                self.operand.to_iterator()
            )

    @dataclass
    class RenameRelation(RelationalGuy):
        name: str
        operand: RelationalAlgebra.RelationalGuy
        def schema(self):
            return [
                Table.ColDef(
                    self.name + '.' + col.name.split('.')[-1],
                    col.type
                )
                for col in self.operand.schema()
            ]

    @dataclass
    class OrderBy(RelationalGuy):
        order_items: list[SQL.Select.OrderByItem]
        operand: RelationalAlgebra.RelationalGuy
        def schema(self):
            return self.operand.schema()

        def to_iterator(self) -> Executor.TupleIterator:
            in_schema = self.operand.schema()
            with ExpressionContext.current_schema.set(in_schema) :
                for item in self.order_items :
                    item.expr.bake_indices()
            return Executor.Sort(self.operand.to_iterator(), in_schema, self.order_items)

    @dataclass
    class Limit(RelationalGuy):
        n: int
        operand: RelationalAlgebra.RelationalGuy
        def schema(self):
            return self.operand.schema()

        def to_iterator(self) -> Executor.TupleIterator:
            return Executor.Limit(self.operand.to_iterator(), self.n)

    @dataclass
    class Aggregate(RelationalGuy):
        by: list[SQL.Attribute]
        # the aggregate class needs to do the calculation for select, having and orderby, will store the results with temporary columns
        # then the corresponding select and orderby guys will use temporary column names
        select_items: list[tuple[Expr.ScalarExpression, Table.ColDef]]
        having: tuple[Expr.BooleanExpression, Table.ColDef] | None
        orderby: list[tuple[Expr.ScalarExpression, Table.ColDef]]
        operand: RelationalAlgebra.RelationalGuy

        # schema cols are: self.by, self.select_items, self.having, self.orderby
        def schema(self):
            child_schema = self.operand.schema()

            out_schema:list[Table.ColDef] = []
            try :
                out_schema += [attribute.resolve_anonymous(child_schema)[1] for attribute in self.by]
            except StopIteration :
                raise TypeError(f'could not find one of these columns: {self.by} in the context {[x.name for x in child_schema]}')
            out_schema += [x[1] for x in self.select_items]
            if self.having:
                out_schema += [self.having[1]]
            out_schema += [x[1] for x in self.orderby]
            
            return out_schema

        def to_iterator(self) -> Executor.TupleIterator:
            schema = self.schema()
            with ExpressionContext.current_schema.set(self.operand.schema()):
                for expression, _ in self.select_items + ([self.having] if self.having else []) + self.orderby :
                    expression.bake_indices()
                for expression in self.by :
                    expression.bake_indices()
            return Executor.HashAggregate(
                self.operand.to_iterator(),
                self.by,
                [x[0] for x in self.select_items + ([self.having] if self.having else []) + self.orderby],
                self.schema()
            )

    @dataclass
    class Cross(RelationalGuy):
        left: RelationalAlgebra.RelationalGuy
        right: RelationalAlgebra.RelationalGuy
        def schema(self):
            return self.left.schema() + self.right.schema()

    @dataclass
    class NaturalJoin(RelationalGuy):
        left: RelationalAlgebra.RelationalGuy
        right: RelationalAlgebra.RelationalGuy
        shared_cols: list[Table.ColDef]
        def schema(self):
            return self.left.schema() + self.right.schema()

#python has awesome builtin tuple comparison so the key is just another tuple
#python tuple comparison also happens to happen in the exact order I want????
def make_expression_evaluator(expression_list:Sequence[Expr.ExpressionBase]):
    exprs = tuple(expr for expr in expression_list)
    def eval(tup:tuple):
        ExpressionContext.current_tuple.set(tup)
        return tuple(
            expr.eval() for expr in exprs
        )
    return eval

def make_aggregate_evaluator(expression_list:Sequence[Expr.ExpressionBase]):
    exprs = tuple(expr for expr in expression_list)
    def aggregate_step(tup:tuple):
        ExpressionContext.current_tuple.set(tup)
        return tuple(
            expr.aggregate_step() for expr in exprs
        )

    evaluator = make_expression_evaluator(expression_list)

    def flush(last_tuple: tuple | None) -> tuple :
        try :
            ExpressionContext.current_tuple.set(last_tuple)
            return evaluator(last_tuple)
        except (TypeError, IndexError) as e:
            if last_tuple is None :
                return ('undefined',) * len(expression_list)
            else: raise e
    
    return aggregate_step, flush

import operator

from collections.abc import Sequence

class Executor:

    class Executable:
        fs_log: Logging.FilesystemUsageTrace
        def __post_init__(self):
            self.fs_log = Logging.FilesystemUsageTrace()

        def eval_repl(self):
            self.eval()
            print(f"{self.fs_log.page_reads} pages read, {self.fs_log.page_writes} pages written")
        
        def eval(self):
            raise NotImplementedError(self.__class__.__name__)

    class TupleIterator(Executable):
        tuples_out: int = 0
        comparisons: int = 0

        def eval_repl(self): raise NotImplementedError(self.__class__.__name__)

        def tuples(self) -> Generator[tuple]:
            raise NotImplementedError()

    @dataclass
    class Query(Executable):
        tuples: Executor.TupleIterator

        def eval_repl(self):
            # TODO table style printing
            pprint(self.eval())

        def eval(self):
            return list(self.tuples.tuples())

    @dataclass
    class ReturnLast(Executable):
        plans: list[Executor.Executable]

    @dataclass
    class Scan(TupleIterator):
        tablename: str
        schema: list[Table.ColDef]

        def tuples(self) -> Generator[tuple]:
            db = ExecutionContext.cur_database.get()
            assert db
            with Logging.attribute_io(self.fs_log):
                for row in db.read_rows_from_table(self.tablename, self.schema) :
                    self.tuples_out += 1
                    yield row

    @dataclass
    class OneEmptyRow(TupleIterator):
        def tuples(self): yield from []

    @dataclass
    class Limit(TupleIterator):
        operand: Executor.TupleIterator
        n: int

        def tuples(self):
            yield from (x for x, _ in zip(self.operand.tuples(), range(self.n)))

    @dataclass
    class Select(TupleIterator):
        predicate: Expr.BooleanExpression | Expr.ScalarExpression
        source: Executor.TupleIterator

        def tuples(self):
            for row in self.source.tuples() :
                ExpressionContext.current_tuple.set(row)
                if not self.predicate.eval() : continue
                self.tuples_out += 1
                yield row

    @dataclass
    class ProjectCompute(TupleIterator):
        items: list[Expr.ScalarExpression]
        source: Executor.TupleIterator

        def tuples(self):
            items = self.items
            for row in self.source.tuples() :
                ExpressionContext.current_tuple.set(row)
                self.tuples_out += 1
                yield tuple(
                    item.eval() for item in items
                )

    @dataclass
    class Sort(TupleIterator):
        source: Executor.TupleIterator
        source_schema: list[Table.ColDef]
        by: list[SQL.Select.OrderByItem]

        # https://discuss.python.org/t/reverse-multiple-string-sorting-via-key-function/103820

        def sorted(self, tuples:list[tuple]):
            key = make_expression_evaluator([x.expr for x in self.by])
            tuples_with_keys = [(x, key(x)) for x in tuples]

            for i, item in reversed(list(enumerate(self.by))) :
                order = item.order
                tuples_with_keys = sorted(tuples_with_keys, key=lambda row : row[1][i], reverse= order=='DESC')

            return [x[0] for x in tuples_with_keys]

        # are they in the right order?
        def compare(self, tup1:tuple, tup2:tuple):

            for item in self.by :

                ExpressionContext.current_tuple.set(tup1)
                key1 = item.expr.eval()
                ExpressionContext.current_tuple.set(tup2)
                key2 = item.expr.eval()

                if key1 == key2 : continue

                return (key1 < key2) ^ (item.order=='DESC') #type: ignore
            return 

        def merge(self, in1:Iterable[tuple], in2:Iterable[tuple]) -> Generator[tuple]:
            in1 = iter(in1)
            in2 = iter(in2)
            tup1: tuple
            tup2: tuple

            try :
                tup1 = next(in1)
            except StopIteration:
                yield from in2
                return

            try :
                tup2 = next(in2)
            except StopIteration:
                yield tup1
                yield from in1
                return

            
            while True:
                try :
                    while self.compare(tup1, tup2):
                        yield tup1
                        tup1 = next(in1)
                except StopIteration:
                    yield tup2
                    yield from in2
                    return

                try :
                    while not self.compare(tup1, tup2):
                        yield tup2
                        tup2 = next(in2)
                except StopIteration:
                    yield tup1
                    yield from in1
                    return

        
        def tuples(self) -> Generator[tuple]:
            
            MEMORY_BUDGET = ExecutionContext.memory_budget_tuples.get()
            db = ExecutionContext.database()
            child_generator = self.source.tuples()

            with Logging.attribute_io(self.fs_log):
                temporary_files:list[Database.TemporaryStore] = []
                in_memory = []
                try:
                    while True:
                        in_memory = []
                        for i in range(MEMORY_BUDGET):
                            in_memory.append(next(child_generator))

                        in_memory = self.sorted(in_memory)
                        temporary_files.append(db.make_temporary_store(in_memory, self.source_schema))

                except StopIteration:
                    pass

                in_memory = self.sorted(in_memory)

                while len(temporary_files) > 1 :
                    # i think this is really clever :3
                    file1 = temporary_files.pop(0)
                    file2 = temporary_files.pop(0)
                    newfile = db.make_temporary_store(
                        self.merge(file1.retrieve_rows(),file2.retrieve_rows()), 
                        self.source_schema
                    )
                    file1.deallocate()
                    file2.deallocate()
                    temporary_files.append(newfile)

                if len(temporary_files) == 1:
                    file = temporary_files.pop()
                    yield from self.merge(file.retrieve_rows(), in_memory)
                    file.deallocate()
                else:
                    yield from in_memory
        

    @dataclass
    class HashAggregate(TupleIterator):
        operand: Executor.TupleIterator

        # grrrrrr https://hackmd.io/@vickyliin/ry66U__s0
        # need a covariant collection cause this is basicallay readonly
        key: Sequence[Expr.ExpressionBase]
        aggregators: Sequence[Expr.ExpressionBase]
        schema: list[Table.ColDef]

        def tuples(self) -> Generator[tuple, None, None]:
            MEMORY_BUDGET = ExecutionContext.memory_budget_tuples.get()
            db = ExecutionContext.database()
            child_generator = self.operand.tuples()

            eval_fn = make_expression_evaluator(self.aggregators)
            key_fn = make_expression_evaluator(self.key)
            aggregate_step, flush = make_aggregate_evaluator([*self.key, *self.aggregators])

            with Logging.attribute_io(self.fs_log):

                in_memory: dict[tuple, list[tuple]] = {}
                #maybe theres a better way to do this, but I make one file for each unique key
                buckets: dict[tuple, list[Database.TemporaryStore]] = {}

                memory_usage = 0
                try :
                    while True:
                        while memory_usage < MEMORY_BUDGET :
                            row = next(child_generator)
                            memory_usage += 1
                            key = key_fn(row)
                            if key in in_memory :
                                in_memory[key].append(row)
                            else :
                                in_memory[key] = [row]
                                memory_usage += 1
                        
                        for key in list(in_memory.keys()) :
                            if key in buckets :
                                memory_usage -= len(in_memory[key])
                                memory_usage -= 1
                                buckets[key].append(db.make_temporary_store(in_memory[key], self.schema))
                                del in_memory[key]
                            else :
                                buckets[key] = []
                                memory_usage += 1

                        assert memory_usage == len(buckets.keys())
                        if memory_usage > MEMORY_BUDGET :
                            raise MemoryError(f'HashAggregate tried to write more than {MEMORY_BUDGET} keys')

                except StopIteration:
                    pass

                for key in set.union(set(in_memory.keys()), set(buckets.keys())) :
                    row = None
                    if key in in_memory:
                        for row in in_memory[key] :
                            print(row)
                            aggregate_step(row)
                    if key in buckets :
                        for bucket in buckets[key] :
                            for row in bucket.retrieve_rows() :
                                print(row)
                                aggregate_step(row)
                    last_row:tuple | None = row
                    yield flush(last_row)


    class SortAggregate(TupleIterator):
        key: Callable[[tuple], tuple] | None

        def tuples(self) -> Generator[tuple, None, None]:
            pass

    class HashJoin(TupleIterator):
        left: Executor.TupleIterator
        right: Executor.TupleIterator
        
        # equality_pairs: 
                

    

    @dataclass
    class InsertInto(Executable):
        table: Table
        data: list[list[Expr.ScalarExpression]]

        def eval(self):
            data_generator = (tuple(item.eval() for item in row) for row in self.data)

            db = ExecutionContext.database()
            with Logging.attribute_io(self.fs_log):
                db.write_rows_to_table(self.table.name, data_generator, self.table.schema)


    @dataclass
    class CreateTable(Executable):
        table: Table

        def eval(self):
            db = ExecutionContext.database()
            with Logging.attribute_io(self.fs_log):
                db.create_table(self.table)

            


# @dataclass
# class Relation:
#     cols: list[str]
#     data: list[list[str | int | float]]

#     _column_lookup: dict[str, int]

#     def __init__(self, cols:list[str], data:list[list[str|int|float]]) -> None:
#         self.cols = cols
#         self.data = data

#         self._column_lookup = dict(
#             (col, i) for i, col in enumerate(cols)
#         )

#     def index(self, i:int) -> BoundTuple:
#         return BoundTuple(self.data[i], self)

#     def bound_tuples(self) -> Generator[BoundTuple]:
#         for tup in self.data :
#             yield BoundTuple(tup, self) # TODO performance: malloc will slow things down here

#     def prettyprint(self):

#         column_widths = [len(col) + 4 for col in self.cols]

#         def print_aligned(objs:list):
#             for o, w in zip(objs, column_widths):
#                 print(str(o).ljust(w), end='')
#             print()

#         print_aligned(self.cols)
        
#         for t in self.data :
#             print_aligned(t)

# @dataclass
# class BoundTuple:
#     data: list[str | int | float]
#     table: Relation
    
# class AlgebraNode:
#     allowed_types:list[type] = [object]
#     counter:int = 0

#     def is_allowed_type(self, arg:Any) -> bool:
#         return any(isinstance(arg, T) for T in self.allowed_types)

#     def eval(self, bound_tuples:list[BoundTuple], known_relations:dict[str, Relation]) -> Any:
#         raise NotImplementedError()

# class RelationExpression(AlgebraNode):
#     def eval(self, *a, **kwa) -> Relation:
#         raise NotImplementedError()


from itertools import chain

# def match_attribute_name_to_tuples(attribute_name:str, bound_tuples:list[BoundTuple]) -> list[tuple[int,int]]:

#     def match_one_tuple(bound_tuple:BoundTuple) :
#         for colname in bound_tuple.table.cols :
#             if colname == attribute_name or colname.split('.')[-1] == attribute_name :
#                 yield bound_tuple.table._column_lookup[colname]

#     if len(bound_tuples) == 2 :
#         if attribute_name.startswith('left.') :
#             return [(0, j) for _, j in match_attribute_name_to_tuples(attribute_name.split('.')[-1], [bound_tuples[0]])]
#         if attribute_name.startswith('right.') :
#             return [(1, j) for _, j in match_attribute_name_to_tuples(attribute_name.split('.')[-1], [bound_tuples[1]])]

#     def iter_matches():
#         for i, t in enumerate(bound_tuples) :
#             yield from map(lambda j : (i,j), match_one_tuple(t))

#     return list(iter_matches())

# @dataclass
# class NamedAttribute(ScalarExpression):
#     attribute_name: str

#     _index_cache: tuple[int, int] | None = None

#     def use_cache(self, bound_tuples:list[BoundTuple]):
#         assert self._index_cache

#         i, j = self._index_cache

#         assert i < len(bound_tuples)
#         assert j < len(bound_tuples[i].data)

#         assert bound_tuples[i].table.cols[i].split('.')[-1] == self.attribute_name
#         return bound_tuples[i].data[j]

    
#     def eval(self, bound_tuples:list[BoundTuple], *a, **kwa):

#         if len(bound_tuples) == 0 :
#             raise NameError(f'attribute used in empty context: {self.attribute_name}')

#         try :
#             return self.use_cache(bound_tuples)
#         except :
#             self._index_cache = None

#         possible_matches = match_attribute_name_to_tuples(self.attribute_name, bound_tuples)
#         if len(possible_matches) == 0 :
#             raise NameError(f'Could not find attribute {self.attribute_name}')
#         if len(possible_matches) > 1 :
#             if len(bound_tuples) == 2 :
#                 raise NameError(f'{self.attribute_name} is ambiguous in this context. Use the left. and right. prefixes to disambiguate')
#             else :
#                 raise NameError(f'{self.attribute_name} is ambiguous in this context')

#         self._index_cache = possible_matches[0]
#         i, j = possible_matches[0]

#         return bound_tuples[i].data[j]

# @dataclass
# class NamedRelation(RelationExpression):
#     relation_name: str
#     def eval(self, bound_tuples, known_relations:dict[str, Relation]) -> Relation:
#         try :
#             relation = known_relations[self.relation_name]

#             return Relation(
#                 cols = [
#                     '.'.join(([self.relation_name] + c.split('.'))[-2:])
#                     for c in relation.cols
#                 ],
#                 data=relation.data
#             )
#         except KeyError as e :
#             raise NameError(f'Not a known relation: {self.relation_name}')



# @dataclass
# class UnaryRelational(RelationExpression):
#     relation: RelationExpression

#     def eval(self, *a, **kwa) -> Relation:
#         return self.operation(self.relation.eval(*a, **kwa))

#     def operation(self, r:Relation) -> Relation:
#         raise NotImplementedError()

# def project(self:Project, r:Relation) -> Relation:

#     projected_indices = []
#     used_cols = []
#     for i, col in enumerate(r.cols) :
#         projected_col = next((x for x in self.columns if col in x or col.split('.')[-1] in x), None)
#         if projected_col :
#             projected_indices.append(i)
#             used_cols.append(projected_col)

#     missed_cols = [x for x in self.columns if x not in used_cols]

#     if len(missed_cols) > 0 :
#         raise NameError(f"Projection failed, some colmmns not found: {', '.join(missed_cols)}")

#     return Relation(
#         cols=[r.cols[i] for i in projected_indices],
#         data=[
#             [d[i] for i in projected_indices]
#             for d in r.data
#         ]
#     )

# def select(self:Select, r:Relation) -> Relation:
#     return Relation(
#         cols=r.cols,
#         data=[
#             d.data
#             for d in r.bound_tuples()
#             if self.predicate.eval([d], {})
#         ]
#     )

# def rename(self:Rename, r:Relation) -> Relation:
#     def rename_col(col:str):
#         if col in self.renames : return self.renames[col]
        
#         split = col.split('.')
#         if len(split) == 2 and split[1] in self.renames : return f'{split[0]}.{self.renames[split[1]]}'
#         return col
    
#     return Relation(
#         cols = [rename_col(col) for col in r.cols],
#         data = r.data
#     )
    
# def compute(self:Compute, r:Relation) -> Relation:
#     return Relation(
#         cols = r.cols + [c[1] for c in self.computes],
#         data=[
#             d.data + [computation.eval([d], {}) for computation, _ in self.computes]
#             for d in r.bound_tuples()
#         ]
#     )

# @dataclass
# class Project(UnaryRelational):
#     columns: list[str]
#     operation = project

# @dataclass
# class Select(UnaryRelational):
#     predicate: BooleanExpression
#     operation = select
# @dataclass
# class Rename(UnaryRelational):
#     renames: dict[str, str]
#     operation = rename
# @dataclass
# class Compute(UnaryRelational):
#     computes: list[tuple[AlgebraNode, str]]
#     operation = compute


# @dataclass
# class BinaryRelationalExpression(RelationExpression):
#     left:RelationExpression
#     right:RelationExpression

#     def operation(self, r1:Relation, r2:Relation) -> Relation:
#         raise NotImplementedError()

#     def eval(self, *a, **kwa) -> Relation:
#         return self.operation(
#             self.left.eval(*a, **kwa),
#             self.right.eval(*a, **kwa)
#         )

# def strip_table_prefixes(relation:Relation) -> Relation :
#     stripped = Relation(
#         cols = [col.split('.')[-1] for col in relation.cols],
#         data = relation.data
#     )
#     if len(set(stripped.cols)) < len(stripped.cols) :
#         raise NameError(f'Schema ambiguity after removing relation prefixes: {', '.join(relation.cols)}')
#     return stripped

# def check_shared_columns(r1:Relation, r2:Relation, verb:str):
#     colset1 = set(r1.cols)
#     colset2 = set(r2.cols)

#     if colset1 != colset2 :
#         raise TypeError(f'Cannot perform {verb}: schemas do not match. left: {colset1}, right: {colset2}')

# def union(self, r1:Relation, r2:Relation) -> Relation:

#     r1 = strip_table_prefixes(r1)
#     r2 = strip_table_prefixes(r2)

#     check_shared_columns(r1, r2, 'union')

#     return Relation(
#         cols=r1.cols,
#         data=r1.data + [
#             [t[r2._column_lookup[r1col]] for r1col in r1.cols]
#             for t in r2.data
#         ]
#     )
    
# def intersection(self, r1:Relation, r2:Relation) -> Relation:

#     r1 = strip_table_prefixes(r1)
#     r2 = strip_table_prefixes(r2)

#     check_shared_columns(r1, r2, 'intersection')

#     return Relation(
#         cols=r1.cols,
#         data=[
#             t
#             for t in (
#                 [t[r2._column_lookup[r1col]] for r1col in r1.cols]
#                 for t in r2.data
#             )
#             if t in r1.data
#         ]
#     )

# def subtract(self, r1:Relation, r2:Relation) -> Relation:

#     r1 = strip_table_prefixes(r1)
#     r2 = strip_table_prefixes(r2)

#     check_shared_columns(r1, r2, 'subtraction')
    
#     return Relation(
#         cols=r1.cols,
#         data=[
#             t
#             for t in (
#                 [t[r1._column_lookup[r2col]] for r2col in r2.cols]
#                 for t in r1.data
#             )
#             if t not in r2.data
#         ]
#     )

# def divide(self, r1:Relation, r2:Relation) -> Relation:

#     r1 = strip_table_prefixes(r1)
#     r2 = strip_table_prefixes(r2)

#     if not set(r2.cols).issubset(set(r1.cols)) :
#         raise TypeError('Relation division failed: right side schema must be a subset of left side schema')

#     cols_not_in_r2 = list(set(r1.cols).difference(set(r2.cols)))

#     equivalence_classes:dict[tuple, set] = dict()

#     for t in r1.data :
#         equivalence_key = tuple(t[r1._column_lookup[c]] for c in cols_not_in_r2)
#         residual = tuple(t[r1._column_lookup[c]] for c in r2.cols)

#         if equivalence_key not in equivalence_classes :
#             equivalence_classes[equivalence_key]= set()
        
#         equivalence_classes[equivalence_key].add(residual)

#     valid_equivalence_classes = [
#         list(eq)
#         for eq, residuals in equivalence_classes.items()
#         if residuals == set(r2.data)
#     ]

#     return Relation(
#         cols = cols_not_in_r2,
#         data=valid_equivalence_classes
#     )

# def disambiguate_columns_for_join(r1:Relation, r2:Relation) -> tuple[Relation, Relation] :

#     shared_columns = set(r1.cols).intersection(set(r2.cols))

#     new_r1_cols = [*r1.cols]
#     new_r2_cols = [*r2.cols]

#     for s in shared_columns :
#         i = r1._column_lookup[s]
#         new_r1_cols[i] = f"left.{new_r1_cols[i].split('.')[-1]}"
#         i = r2._column_lookup[s]
#         new_r2_cols[i] = f"right.{new_r2_cols[i].split('.')[-1]}"

#     return (
#         Relation(
#             cols=new_r1_cols,
#             data=r1.data
#         ),
#         Relation(
#             cols=new_r2_cols,
#             data=r2.data
#         )
#     )

# def join(self:GenericJoin, r1:Relation, r2:Relation) -> Relation:

#     _, joiner, jointype = self.jointype

#     if joiner != 'natural' :
#         r1, r2 = disambiguate_columns_for_join(r1, r2)
#     elif joiner == 'natural' :
#         r1 = strip_table_prefixes(r1)
#         r2 = strip_table_prefixes(r2)

#     _join_condition: Callable[[BoundTuple, BoundTuple], bool] = lambda a, b : NotImplemented

#     shared_columns = set(r1.cols).intersection(set(r2.cols))
#     if joiner == 'natural' :
#         _join_condition = lambda t1, t2 : all(
#             t1.data[t1.table._column_lookup[col]]
#             == t2.data[t2.table._column_lookup[col]]
#             for col in shared_columns       
#         )
#     else :
#         _join_condition = lambda t1, t2 : joiner.eval([t1,t2], {})

#     def wrapper(*a):
#         self.counter += 1
#         return _join_condition(*a)
#     join_condition = wrapper
    
#     def get_fully_joined_relation():
#         if jointype == 'inner' :
#             return Relation(
#                 cols = r1.cols + r2.cols,
#                 data = [
#                     t1.data + t2.data
#                     for t1 in r1.bound_tuples()
#                     for t2 in r2.bound_tuples()
#                     if join_condition(t1, t2)
#                 ]
#             )
#         if jointype == 'left' :
#             data = []
#             for t1 in r1.bound_tuples() :
#                 any_matches = False
#                 for t2 in r2.bound_tuples() :
#                     if not join_condition(t1, t2) : continue
#                     any_matches = True
#                     data.append(t1.data + t2.data)
#                 if not any_matches :
#                     data.append(t1.data + ([None] * len(r2.cols)))
#             return Relation(
#                 cols = r1.cols + r2.cols,
#                 data = data
#             )
#         if jointype == 'outer' :
#             #maybe there is a symmetric algorithm for computing outer joins? i don't know it

#             data = []
#             r2_matches = [False] * len(r2.data)

#             for t1 in r1.bound_tuples() :
#                 any_matches = False
#                 for i, t2 in enumerate(r2.bound_tuples()) :
#                     if not join_condition(t1, t2) : continue
#                     any_matches = True
#                     r2_matches[i] = True
#                     data.append(t1.data + t2.data)
#                 if not any_matches :
#                     data.append(t1.data + ([None] * len(r2.cols)))

#             for i, r2_match in enumerate(r2_matches) :
#                 if not r2_match :
#                     data.append(([None] * len(r2.cols)) + r2.data[i])
            
#             return Relation(
#                 cols = r1.cols + r2.cols,
#                 data = data
#             )
#         raise SyntaxError(f'invalid join type: "{jointype}"')

#     r = get_fully_joined_relation()

#     def remove_duplicate_columns(relation:Relation) -> Relation :
#         nonduplicate_indices = []
#         seen_set = set()
#         for i, col in enumerate(relation.cols) :
#             if col in seen_set : continue
#             seen_set.add(col)
#             nonduplicate_indices.append(i)
#         return Relation(
#             cols=[relation.cols[i] for i in nonduplicate_indices],
#             data = [
#                 [t[i] for i in nonduplicate_indices]
#                 for t in relation.data
#             ]
#         )

#     if joiner == 'natural' :
#         return remove_duplicate_columns(r)
#     return r

# def cartesian_product(self, r1:Relation, r2:Relation) -> Relation:

#     if not set(r1.cols).isdisjoint(set(r2.cols)) :
#         raise TypeError(f'Cartesian product must be performed on disjoint schemas. Shared columns: {set(r1.cols).intersection(set(r2.cols))}')

#     return Relation(
#         cols = r1.cols + r2.cols,
#         data = [
#             t1 + t2
#             for t2 in r2.data
#             for t1 in r1.data
#         ]
#     )

    

# class Union(BinaryRelationalExpression):
#     operation = union
# class Intersection(BinaryRelationalExpression):
#     operation = intersection
# class RelationSubtract(BinaryRelationalExpression):
#     operation = subtract
# class RelationDivide(BinaryRelationalExpression):
#     operation = divide
# class CartesianProduct(BinaryRelationalExpression):
#     operation = cartesian_product

# type JoinSpecification = tuple[
#     Literal['join'],
#     Literal['natural'] | BooleanExpression,
#     Literal['inner'] | Literal['left'] | Literal['outer']
# ]

# @dataclass
# class GenericJoin(BinaryRelationalExpression):
#     jointype:JoinSpecification
#     operation = join




from typing import Literal, Generator, Iterable, Iterator

type Token = tuple[Literal['string_literal'] | Literal['identifier'] | Literal['char'], str, int] \
    | tuple[Literal['number'], int, int]

def tokenizer(document: str) -> Generator[Token]:

    current_token = ""
    document_index = 0
    current_state = None # type: ignore

    WHITESPACE = lambda c : c in ' \t\n'

    ALLOWED_SPECIAL_CHARS = lambda c : c in '()[]{}<>=+*/-.,;'

    IDENTIFIER_BEGIN = lambda c : "a" <= c <= "z" or "A" <= c <= "Z" or c == '_'
    NUMBER = lambda c : "0" <= c <= "9"
    IDENTIFIER_BODY = lambda c : IDENTIFIER_BEGIN(c) or NUMBER(c)

    STRING_BEGIN = lambda c : c == "\""
    STRING_END = lambda c : c == "\""
    STRING_ESCAPE = lambda c : c == "\\"

    def escaped_string(next_char) -> Generator[Token]:
        nonlocal current_state, current_token
        current_token += next_char
        current_state = string
        yield from []

    def string(next_char) -> Generator[Token]:
        nonlocal current_state, current_token

        if STRING_END(next_char) :
            yield ('string_literal', current_token, document_index)
            current_state = document_begin
        elif STRING_ESCAPE(next_char) :
            current_state = escaped_string
        else :
            current_token += next_char
            current_state = string

    def identifier(next_char) -> Generator[Token]:
        nonlocal current_state, current_token

        if IDENTIFIER_BODY(next_char):
            current_token += next_char
        else:
            current_state = document_begin
            yield ('identifier', current_token, document_index-1)
            yield from document_begin(next_char)
        yield from []

    def number(next_char) -> Generator[Token]:
        nonlocal current_state, current_token
        if NUMBER(next_char) :
            current_token += next_char
        else :
            yield ('number', int(current_token), document_index-1)
            current_state = document_begin
            yield from document_begin(next_char)
        yield from []

    def document_begin(next_char: str) -> Generator[Token]:
        nonlocal current_state

        if IDENTIFIER_BEGIN(next_char) :
            current_state = identifier
            yield from identifier(next_char)
        elif STRING_BEGIN(next_char):
            current_state = string
        elif NUMBER(next_char) :
            current_state = number
            yield from number(next_char)
        elif WHITESPACE(next_char):
            pass
        elif ALLOWED_SPECIAL_CHARS(next_char):
            yield ('char', next_char, document_index)
        else:
            raise SyntaxError(f'unexpected character: "{next_char}"')
        yield from []
    current_state:Callable[..., Generator[Token]] = document_begin

    def document_loop() -> Generator[Token]:
        nonlocal document_index
        for character in document :
            yield from current_state(character)
            document_index += 1

        if len(current_token) > 0 :
            if current_state in [identifier, number] :
                yield from current_state(' ')
            elif current_state in [string, escaped_string] :
                raise SyntaxError('expected string to terminate at end of input')
            

    for token in document_loop():
        yield token
        current_token = ""


def is_token_terminal(token: str | Terminal | None):
    return type(token) != str

@dataclass
class ParsingItem:
    start:int
    rule: list[str | Terminal]
    goal: str
    progress:int = 0

    @property
    def next_token(self):
        return self.rule[self.progress] if self.progress < len(self.rule) else None

    @property
    def is_completed(self) -> bool:
        return self.progress == len(self.rule)

    @property
    def action_needed(self):
        if self.is_completed : return 'complete'
        
        waiting_on_terminal = is_token_terminal(self.next_token)

        return 'scan' if waiting_on_terminal else 'predict'

    @staticmethod
    def token_to_str(token: str | Terminal):
        return token.__str__()

    def __str__(self) -> str:
        return f"{self.goal} -> {' '.join(map(self.token_to_str, self.rule[:self.progress]))} . {' '.join(map(self.token_to_str, self.rule[self.progress:]))}  ({self.start})"

@dataclass
class Recognizer:

    document: list[Token]
    real_string_input: str
    grammar: grammartype = field(default_factory=lambda : sql_grammar)
    state_sets: list[list[ParsingItem]] = field(default_factory=lambda : [])

    def item_already_exists(self, i, new_item:ParsingItem):
        return any(
            other.rule == new_item.rule and 
            other.progress == new_item.progress and 
            other.start == new_item.start and 
            other.goal == new_item.goal
            for other in self.state_sets[i]
        )

    @staticmethod
    def repr_state_sets(state_sets) -> str :
        return "\n".join(
            f"=== {i} ===\n{'\n'.join(map(str, state_set))}"
            for i, state_set in enumerate(state_sets)
        )

    def complete(self, i, j):

        item:ParsingItem = self.state_sets[i][j]
        assert item.is_completed

        for other_item in self.state_sets[item.start] :

            if other_item.next_token != item.goal : continue

            next_item = ParsingItem(
                start = other_item.start,
                progress = other_item.progress + 1,
                rule = other_item.rule,
                goal = other_item.goal,
            )

            if self.item_already_exists(i, next_item) : continue

            self.state_sets[i].append(next_item)

    def predict(self, i, j):

        item:ParsingItem = self.state_sets[i][j]
        next_token = item.next_token
        assert isinstance(next_token, str)

        child_rules = self.grammar[next_token]

        for child_rule in child_rules :

            new_item = ParsingItem(rule=child_rule, goal=next_token, start=i)
            if self.item_already_exists(i, new_item) : continue

            self.state_sets[i].append(new_item)

    def scan(self, i, j):
        item:ParsingItem = self.state_sets[i][j]
        terminal_predicate = item.next_token
        assert isinstance(terminal_predicate, Callable)

        if i + 1 >= len(self.state_sets) or i >= len(self.document) : return

        next_symbol_in_stream = self.document[i]

        if terminal_predicate(next_symbol_in_stream) :
            next_item = ParsingItem(
                start = item.start,
                progress = item.progress + 1,
                rule = item.rule,
                goal = item.goal
            )

            if self.item_already_exists(i+1, next_item) : return
            self.state_sets[i+1].append(next_item)

    def diagnose_problem(self):

        if len(self.document) == 0 : 
            raise SyntaxError('recognizer got empty document, or no tokens were read')

        """
        1. invert the state sets, complete and incomplete
        2. find the maximum k for which there is a ((0) ^ -> alpha (end=k)) (there may be multiple items)
        3. since the parse failed, that item(s) still has a next_token. it is not complete
        4. recurse through next_token until they are all terminals. Then output, "expected one of (terminal1, terminal2) at k" 
        """

        inverted_state_sets = Parser.invert_items(self.state_sets, unsafe=True)

        def find_partially_completed_items(i:int, goal:str) -> list[InvertedItem]:

            candidates = [item for item in inverted_state_sets[i] if item.goal == goal]

            candidates = sorted(candidates, key=lambda item : item.end, reverse=False)
            
            if len(candidates) == 0 :
                # print('no candidates', i, goal)
                return []
            
            farthest_end = max(candidates, key=lambda c : c.end).end
            # print(goal, farthest_end)
            return [item for item in candidates]
            
            # print(candidates)
            # quit()
        seen_set:set[InvertedItem] = set()
        def diagnose_recursively(item:InvertedItem) -> set[InvertedItem]:
            if item in seen_set : return set()
            seen_set.add(item)

            
            # assert item.progress < len(item.rule)
            if item.progress == len(item.rule) : return set()

            if is_token_terminal(item.next_token) :
                assert is_token_terminal(item.next_token)
                return set([item]) #type: ignore
            else :
                next_goal = item.next_token
                assert isinstance(next_goal, str)

                items_which_would_have_completed_this_one = find_partially_completed_items(item.end, next_goal)

                out:set[InvertedItem] = set()
                for item in items_which_would_have_completed_this_one :
                    out.update(diagnose_recursively(item))

                return out
        
        items_waiting_for_terminal = diagnose_recursively(
            find_partially_completed_items(0, START_SYMBOL)[0]
        )
        
        farthest_parse_distance = max(items_waiting_for_terminal, key=lambda c : c.end).end
        farthest_parsed_items = [x for x in items_waiting_for_terminal if x.end == farthest_parse_distance and x.end > 0]

        def get_error_message(problem_items: list[InvertedItem]) -> str:

            problem_items = sorted(problem_items,key=lambda item : len(item.goal))

            previous_token_document_pos = self.document[max(problem_items[0].end - 1, 0)][2]

            preview_slice = slice(max(0,previous_token_document_pos-40), min(previous_token_document_pos+5, len(self.real_string_input)))

            document_neighbourhood = self.real_string_input[preview_slice]
            marker = ''.join([('^' if i == previous_token_document_pos else ' ') for i in range(len(self.real_string_input))][preview_slice])

            def terminal_to_str(item:InvertedItem):
                t:Terminal = item.next_token #type: ignore
                if t == identifier : return 'an identifier'
                if t == decimal : return 'a number'
                return f"'{t.__str__()}'"

            recommendations = []
            for item in problem_items :
                recommendation = terminal_to_str(item)
                if recommendation not in recommendations :
                    recommendations.append(recommendation)

            return f"did you mean:\n{', or '.join(recommendations)} \nat '{document_neighbourhood}' ?" \
                 f"\n     {marker}"

        # TODO this is a bit of a hack
        if len(farthest_parsed_items) == 0 :
            raise SyntaxError('Failed to parse beginning of string')

        raise SyntaxError(get_error_message(farthest_parsed_items))

    def earley_recognize(self):

        self.state_sets = [
            [] for x in self.document
        ] + [[]]

        self.state_sets[0] = [
            ParsingItem(rule=x, start=0, goal=START_SYMBOL)
            for x in self.grammar[START_SYMBOL]
        ]

        for i in range(len(self.document) + 1) :
            j = 0
            while j < len(self.state_sets[i]):

                match self.state_sets[i][j].action_needed:
                    case 'predict' :
                        self.predict(i, j)
                    case 'scan' :
                        self.scan(i, j)
                    case 'complete' :
                        self.complete(i, j)
                j += 1

        was_parse_successful = any(
            item.start == 0 and item.is_completed and item.goal==START_SYMBOL for item in self.state_sets[-1]
        )

        if not was_parse_successful :
            # print(
            #     self.repr_state_sets(self.state_sets)
            # )
            self.diagnose_problem()

        def remove_all_incomplete_items():

            for i, state_set in enumerate(self.state_sets) :
                self.state_sets[i] = [
                    item
                    for item in state_set
                    if item.is_completed
                ]

        # print([len(x) for x in self.state_sets])

        # print(
        #     self.repr_state_sets(self.state_sets)
        # )

        remove_all_incomplete_items()

        return was_parse_successful

@dataclass
class InvertedItem(ParsingItem):
    end: int = 0

    @staticmethod
    def from_item(item:ParsingItem, i:int, unsafe=False):
        if not unsafe:
            assert item.progress == len(item.rule)
        return InvertedItem(
            start=item.start,
            end=i,
            goal=item.goal,
            rule=item.rule,
            progress=item.progress
        )

    def __hash__(self) -> int:
        return str(self).__hash__()

    def __str__(self) -> str:
        return f"{self.start} {self.goal} -> {' '.join(map(self.token_to_str, self.rule[:self.progress]))} . {' '.join(map(self.token_to_str, self.rule[self.progress:]))}  ({self.end})"
    

class Parser:

    inverted_items: list[list[InvertedItem]]
    document: list[Token]
    seen_set:list[InvertedItem]

    def __init__(self, items: list[list[ParsingItem]], document: list[Token]):
        
        assert len(items) > 0
        
        self.inverted_items = Parser.invert_items(items)
        self.document = document

        self.seen_set = list()

        # print(Recognizer.repr_state_sets(self.inverted_items))

    @dataclass
    class Node:
        children: list[Parser.Node | Token]
        item:InvertedItem

        @property
        def symbol(self) -> str:
            return self.item.goal

        def to_printable_graph(self):
            return (self.symbol, [
                child if isinstance(child, tuple) else child.to_printable_graph() for child in self.children
            ])

        def prettyprint(self, indentation_level:int=0, simple=False):
            SPACE = '  '
            if (len(self.children) > 1) or not simple :                
                print(SPACE * indentation_level + self.item.goal)
            for child in self.children :
                if isinstance(child, Parser.Node) :
                    child.prettyprint(indentation_level+1, simple=simple)
                else :
                    print(SPACE * (indentation_level+1) + str(child))

    @staticmethod
    def invert_items(items: list[list[ParsingItem]], unsafe=False) -> list[list[InvertedItem]]:
        out = [[] for x in items]

        for i, state_set in enumerate(items):
            for item in state_set :
                out[item.start].append(InvertedItem.from_item(item, i, unsafe))

        return out

    def get_max_length_item(self, i:int, symbol:str, end:int) -> InvertedItem:

        state_set = self.inverted_items[i]

        try :
            return max(
                [item for item in state_set if item.goal == symbol and item not in self.seen_set and item.end <= end],
                key = lambda item : item.end,
            )
        except ValueError :
            raise RuntimeError(f"is the grammar ambiguous? ", i, symbol, end)

    def create_tree(self, i=0, symbol=START_SYMBOL, end=-1, recursive_depth:int = 0) -> Node :
        if end == -1 : end = len(self.document)

        # print(
        #     Recognizer.repr_state_sets(self.inverted_items)
        # )

        # print('    ' * recursive_depth, end=" ")
        # print(i, symbol, end)
        item = self.get_max_length_item(i, symbol, end)
       
        # print(str(item))
        self.seen_set.append(item)

        # print(f"={i}= {item.__str__()}")

        if symbol == START_SYMBOL and item.end != len(self.document) :
            print(i, symbol, item)
            raise SyntaxError(f'Failed to fully parse input')

        children:list[Parser.Node | Token] = []

        document_position = i
        
        for child_symbol in item.rule :

            if is_token_terminal(child_symbol) :
                children.append(self.document[document_position])
                document_position += 1
            else:
                assert isinstance(child_symbol, str)
                try :
                    child_node = self.create_tree(document_position, child_symbol, end=item.end, recursive_depth=recursive_depth+1)
                except BaseException as e :
                    print('asdasdasdasdasasdsd')
                    Parser.Node(item=item, children=children).prettyprint(simple=False)
                    exit()

                children.append(child_node)
                document_position = child_node.item.end

        return Parser.Node(
            item=item,
            children=children
        )

from itertools import chain
def dict_union(d1:dict, d2:dict):
    return dict(
        chain(d1.items(), d2.items())
    )


from math import log10, floor    
class SqlTreeReducer:
    @classmethod
    def ast(cls, node:Parser.Node) -> SQL.SQLNode | None:

        statements = [x for x in cls.reduce(node) if x is not None]
        assert isinstance(statements, list)
        if len(statements) == 0 : return None

        if len(statements) == 1 :
            return statements.pop()
        else:
            root = SQL.ChainStatements(statements)

        return root
    
    @classmethod
    def make_sql_tokens_uppercase(cls, node:Parser.Node):
        for i, (token_or_node, target) in enumerate(zip(node.children, node.item.rule)) :
            if not isinstance(token_or_node, tuple): continue
            kind, data, charpos = token_or_node
            if target.__str__() == target.__str__().upper() and kind != 'number' and isinstance(data, str) :
                node.children[i] = (kind, data.upper(), charpos)
    
    @classmethod
    def reduce(cls, node:Parser.Node) -> Any:
        
        cls.make_sql_tokens_uppercase(node)

        match node.item.goal, *node.children :

            # list
            case nonterminal, Parser.Node() as element if nonterminal.endswith('_list') :
                return [cls.reduce(element)]
            case nonterminal, Parser.Node() as element, Parser.Node() as rest_of_list if nonterminal.endswith('_list') :
                return [cls.reduce(element)] + cls.reduce(rest_of_list)
            case nonterminal, Parser.Node() as element, (_, _, _), Parser.Node() as rest_of_list if nonterminal.endswith('_list') :
                return [cls.reduce(element)] + cls.reduce(rest_of_list)
            case nonterminal, Parser.Node() as element, (_, _, _) if nonterminal.endswith('_list') :
                return [cls.reduce(element)]

            case 'identifier_list', ('identifier', element, _) :
                return [element]
            case 'identifier_list', ('identifier', element, _), Parser.Node() as rest_of_list :
                return [element] + cls.reduce(rest_of_list)
            case 'identifier_list', ('identifier', element, _), (_, _, _), Parser.Node() as rest_of_list :
                return [element] + cls.reduce(rest_of_list)

            # expression grammar

            case 'number', ('number', n, _) :
                return Expr.ScalarLiteral(n, int)
            case 'number', ('number', n, _), ('char', '.', _), ('number', m, _) :
                return Expr.ScalarLiteral( float(n) + float(m) * (10) ** (-(1 + floor(log10(m)))), float )
            case 'number', ('char', '.', _), ('number', m, _) :
                return Expr.ScalarLiteral( float(m) * (10) ** (-(1 + floor(log10(m)))), float )


            case 'additive', Parser.Node() as left, ('char', '+', _), Parser.Node() as right :
                return Expr.Add( cls.reduce(left), cls.reduce(right) )
            case 'additive', Parser.Node() as left, ('char', '-', _), Parser.Node() as right :
                return Expr.Subtract( cls.reduce(left), cls.reduce(right) )
            case 'multiplicative', Parser.Node() as left, ('char', '*', _), Parser.Node() as right :
                return Expr.Multiply( cls.reduce(left), cls.reduce(right) )
            case 'multiplicative', Parser.Node() as left, ('char', '/', _), Parser.Node() as right :
                return Expr.Divide( cls.reduce(left), cls.reduce(right) )
            case 'unm', (_, '-', _), Parser.Node() as operand :
                return Expr.Unm(cls.reduce(operand))

            case 'additive', ('char', '-', _), Parser.Node() as operand :
                return Expr.Unm(cls.reduce(operand))

            case _, ('string_literal', s, _) :
                return Expr.ScalarLiteral(s, ("varchar", len(s)))        

            case 'condition', Parser.Node() as left, ('char', '=', _), Parser.Node() as right :
                return Expr.Eq(cls.reduce(left), cls.reduce(right))
            case 'condition', Parser.Node() as left, ('char', '<', _), Parser.Node() as right :
                return Expr.Less(cls.reduce(left), cls.reduce(right))
            case 'condition', Parser.Node() as left, ('char', '>', _), Parser.Node() as right :
                return Expr.Less(cls.reduce(right), cls.reduce(left))
            case 'condition', Parser.Node() as left, ('char', '=', _), ('char', '=', _), Parser.Node() as right :
                return Expr.Eq(cls.reduce(left), cls.reduce(right))
            case 'condition', Parser.Node() as left, ('char', '<', _), ('char', '=', _), Parser.Node() as right :
                return Expr.Leq(cls.reduce(left), cls.reduce(right))
            case 'condition', Parser.Node() as left, ('char', '>', _), ('char', '=', _), Parser.Node() as right :
                return Expr.Leq(cls.reduce(right), cls.reduce(left))

            case 'disjunct', Parser.Node() as left, (_, 'OR', _), Parser.Node() as right :
                return Expr.Or(cls.reduce(left), cls.reduce(right))
            case 'conjunct', Parser.Node() as left, (_, 'AND', _), Parser.Node() as right :
                return Expr.And(cls.reduce(left), cls.reduce(right))
            case 'not', (_, 'not', _), Parser.Node() as operand :
                return Expr.Not(cls.reduce(operand))

            case 'boolean_literal', ('identifier', 'FALSE', _) :
                return Expr.BooleanLiteral(False)
            case 'boolean_literal', ('identifier', 'TRUE', _) :
                return Expr.BooleanLiteral(True)

            case 'attribute', ('identifier', left, _), _, ('identifier', right, _):
                return SQL.Attribute(table=left, col=right)
            case 'attribute', ('identifier', colname, _):
                return SQL.Attribute(col=colname)

            case "aggregate", (_, "COUNT", _), _, (_, '*', _), _ :
                return Expr.Count('*')
            case "aggregate", (_, "COUNT", _), _, Parser.Node() as operand, _ :
                return Expr.Count(cls.reduce(operand))
            case "aggregate", (_, "MAX", _), _, Parser.Node() as operand, _ :
                return Expr.Max(cls.reduce(operand))
            case "aggregate", (_, "MIN", _), _, Parser.Node() as operand, _ :
                return Expr.Min(cls.reduce(operand))
            case "aggregate", (_, "AVG", _), _, Parser.Node() as operand, _ :
                return Expr.Avg(cls.reduce(operand))

            # sql

            case 'query', Parser.Node() as left, Parser.Node() as operator, Parser.Node() as right :
                return SQL.SetOperator(cls.reduce(left), cls.reduce(right), cls.reduce(operator))
            case 'binary_relational_operator', (_, s, _) : 
                return s
            case 'binary_relational_operator', (_, "UNION", _), (_, "ALL", _) : 
                return "UNION ALL"
            
            
            case 'select', _, *children :
                args = {}
                for c in children:
                    match c:
                        case (_, "DISTINCT", _) :
                            args['distinct'] = True
                        case (_, "AGGREGATE", _) :
                            args['aggregated'] = True
                        case Parser.Node() as node :
                            result = cls.reduce(node)
                            if not isinstance(result, dict): print('huh', result)
                            else:
                                args.update(result)
                
                return SQL.Select(**args)
            
            case 'select_result', (_, '*', _) :
                return {"items": '*'}
            case 'select_result', Parser.Node() as item_list :
                return {"items": cls.reduce(item_list)}
            case 'select_item', Parser.Node() as item, (_, 'AS', _), ('identifier', rename, _) :
                return SQL.Select.Item(cls.reduce(item), rename)

            case 'from', _, Parser.Node() as table_or_subquery :
                return {"from_table": cls.reduce(table_or_subquery)}
            case 'from', _, Parser.Node() as table_or_subquery, Parser.Node() as join_clause :
                joins = cls.reduce(join_clause)
                assert isinstance(joins, list)
                return {"from_table": cls.reduce(table_or_subquery), "from_joins": joins}
            # this code for the join clause sucks
            case 'join_clause', Parser.Node() as operator, Parser.Node() as table_or_subquery, Parser.Node() as condition :
                return [SQL.Join(
                    joinee=cls.reduce(table_or_subquery),
                    on=cls.reduce(condition), 
                    opname=cls.reduce(operator)
                    )]
            case 'join_clause', Parser.Node() as operator, Parser.Node() as table_or_subquery, Parser.Node() as condition, Parser.Node() as additional_join:
                return [SQL.Join(
                    joinee=cls.reduce(table_or_subquery),
                    on=cls.reduce(condition), 
                    opname=cls.reduce(operator)
                    )] + cls.reduce(additional_join)
            case 'join_clause', ('char', ',', _), Parser.Node() as table_or_subquery :
                return [SQL.CommaJoin(joinee=cls.reduce(table_or_subquery))]
            case 'join_clause', ('char', ',', _), Parser.Node() as table_or_subquery, Parser.Node() as additional_join :
                return [SQL.CommaJoin(joinee=cls.reduce(table_or_subquery))] + cls.reduce(additional_join)
            case 'join_condition', _, Parser.Node() as condition :
                return cls.reduce(condition)
            
            case 'table_or_subquery', ('identifier', tablename, _) :
                return SQL.TableName(tablename)
            case 'table_or_subquery', ('identifier', tablename, _), ('identifier', 'AS', _), ('identifier', rename, _) :
                return SQL.TableName(tablename, rename=rename)
            case 'table_or_subquery', _, Parser.Node() as subquery, _, (_, "AS", _), ('identifier', rename, _) :
                return SQL.Subquery(cls.reduce(subquery), rename)

            case 'join_operator', (_, 'JOIN', _) :
                return 'INNER'
            case 'join_operator', (_, jointype, _), (_, 'JOIN', _) :
                return jointype

            case 'where', _, Parser.Node() as condition :
                return {"where": cls.reduce(condition)}
            case 'groupby', _, _, Parser.Node() as attribute_list :
                return {"group_attributes": cls.reduce(attribute_list)}
            case 'having', _, Parser.Node() as condition :
                return {"having": cls.reduce(condition)}
            case 'orderby', _, _, Parser.Node() as orderby_items :
                return {"order_by": cls.reduce(orderby_items)}
            case 'orderby_item', Parser.Node() as expr :
                return SQL.Select.OrderByItem(cls.reduce(expr))
            case 'orderby_item', Parser.Node() as expr, ('identifier', asc_or_desc, _) :
                assert asc_or_desc == 'ASC' or asc_or_desc == 'DESC', asc_or_desc
                return SQL.Select.OrderByItem(cls.reduce(expr), asc_or_desc)
            case 'limit', _, Parser.Node() as limit:
                return {"limit": cls.reduce(limit)}

            case 'create_table', _, _, ('identifier', tablename, _), _, Parser.Node() as column_def_list, _ :
                return SQL.CreateTable(tablename, cls.reduce(column_def_list))
            case 'column_def', ('identifier', col_name, _), Parser.Node() as col_type :
                return Table.ColDef(col_name, cls.reduce(col_type))
            case 'type', (_, 'NUM', _) :
                return int
            case 'type', (_, 'VARCHAR', _) :
                return ("varchar", 255)
            case 'type', (_, 'VARCHAR', _), _, ('number', width, _), _ :
                return ("varchar", width)

            case 'insert', _, _, ('identifier', tablename, _), (_, 'VALUES', _), Parser.Node() as tuple_literal_list :
                return SQL.Insert(into=tablename, data=cls.reduce(tuple_literal_list))
            case 'insert', _, _, ('identifier', tablename, _), _, Parser.Node() as identifier_list, _, (_, 'VALUES', _), Parser.Node() as tuple_literal_list :
                return SQL.Insert(into=tablename, data=cls.reduce(tuple_literal_list), cols=cls.reduce(identifier_list))

            case 'tuple_literal', _, Parser.Node() as tuple_elements, _ :
                return cls.reduce(tuple_elements)

            # trivial cases

            case _, ('char', '(', _), Parser.Node() as child, ('char', ')', _) :
                return cls.reduce(child)
            case _, Parser.Node() as child:
                return cls.reduce(child)
            
            case _, token :
                assert not isinstance(token, Parser.Node)

            



from pprint import pprint

if __name__ == "__main__" :
    pass
    # document = "SELECT a, count(b) AS num_b FROM c, d INNER JOIN (SELECT h FROM k) AS e ON e.a=c.a WHERE TRUE GROUP BY A, B HAVING MAX(A)>0 LIMIT 5"
    # document = "SELECT * from a,b,c,d"
    # document = "SELECT 1;"
    # tokens = list(tokenizer(document))

    # recognizer = Recognizer(document=tokens, real_string_input=document, grammar=sql_grammar)
    # recognizer.earley_recognize()

    # parser = Parser(items = recognizer.state_sets, document=recognizer.document)    
    # parse_tree = parser.create_tree()

    # parse_tree.prettyprint(simple=True)

    # sql_ast = SqlTreeReducer.ast(parse_tree)

    # pprint(sql_ast)
    # sql_ast.typecheck()