from rdbms import Recognizer, Parser, tokenizer, sql_grammar, SqlTreeReducer, MockDatabaseSchemaOnly, ExecutionContext, Table

from pprint import pformat, pprint
from contextlib import contextmanager
# testing utils
def assert_equal(actual, expected):
    assert actual == expected, f'{pformat(actual)} \nwas not equal to \n{pformat(expected)}'

ABC_DATABASE_SCHEMA = MockDatabaseSchemaOnly.from_tables(
    A=[
        ("a", int),
        ("b", ("varchar", 64)), 
    ],
    B=[
        ("c", int)
    ]
)


COMPANY_DATABASE_SCHEMA = MockDatabaseSchemaOnly.from_tables(
    employees=[
        ("eid", int),
        ("managerid", int),
        ("name", ("varchar", 64))
    ],
    employee_departments=[
        ("eid", int),
        ("did", ("varchar",10))
    ],
    departments=[
        ("did", ("varchar", 10)),
        ("deptname", ("varchar", 128)),
    ]
)

COMPANY_DATABASE_SCHEMA_2 = MockDatabaseSchemaOnly.from_tables(
    employees=[
        ("eid", int),
        ("managerid", int),
        ("name", ("varchar", 64)),
        ("salary", int)
    ],
    employee_departments=[
        ("eid", int),
        ("did", ("varchar",10))
    ],
    departments=[
        ("did", ("varchar", 10)),
        ("deptname", ("varchar", 128)),
    ]
)

@contextmanager
def expect_failure(*errors: type[BaseException]):
    
    try :
        yield
    except errors :
        pass
    except BaseException as e :
        raise AssertionError(f"block raised an unexpected error: ", e) from e
    else:
        raise AssertionError(f"block did not raise any errors, was expecting one of: {errors}")

##

def parsetree(document):
    tokens = list(tokenizer(document))
    
    r = Recognizer(document=tokens, real_string_input=document, grammar=sql_grammar)
    r.earley_recognize()

    p = Parser(items=r.state_sets, document=tokens)
    return p.create_tree()

def ast(document):
    tokens = list(tokenizer(document))

    r = Recognizer(document=tokens, real_string_input=document, grammar=sql_grammar)
    r.earley_recognize()

    p = Parser(items=r.state_sets, document=tokens)
    parsetree = p.create_tree()

    return SqlTreeReducer.ast(parsetree)

def test_parse_translate_select_1():
    test_cases = [
        "SELECT 1 as n",
        "SELECT 1 as n;",
        "SELECT 1 as n; SELECT 1 as n",
        "SELECT 1 as n; SELECT 1 as n;",

        "SELECT * FROM Emp as e, Dept as d WHERE e.did = d.did;"
        "SELECT did, COUNT(*) AS n, AVG(salary) AS avg_sal FROM Emp WHERE age > 25 GROUP BY did HAVING COUNT(*) > 5 ORDER BY n DESC LIMIT 10;",
        "SELECT city FROM Emp UNION SELECT city FROM Dept",
        "SELECT t.did, t.n FROM (SELECT did, COUNT(*) AS n FROM Emp GROUP BY did) AS t WHERE t.n > 3;",
        "SELECT a e.d a.b+c.d-(-e.f) AS big_expr g AS f h FROM sometable JOIN someothertable ON d=h LEFT JOIN (select a,b FROM c WHERE d=e) AS asdasd ON a=d GROUP BY a b HAVING c=d",

        "SELECT COUNT(A) AS count_a FROM B;",
        "SELECT a+b as s FROM B GROUP BY a;",
        "SELECT COUNT(a) AS count_a FROM B",
        "SELECT COUNT(a) AS count_a FROM B GROUP BY a;",
        "SELECT COUNT(a) AS count_a FROM B GROUP BY a;",
        "SELECT a FROM B;",
        "SELECT COUNT(a) AS count_a FROM B GROUP BY b;",
        "SELECT b FROM B GROUP BY b;",
        "SELECT a FROM B GROUP BY b;",
    ]

    for document in test_cases:
        print(document)
        assert ast(document) is not None

def test_invalid_parses():
    test_cases = [
        "SELECT 1",
        "SELECT a+b FROM A",
        "SELECT a;;",
        "CREATE TABLE t",
        "SELECT COUNT(*) FROM B",
    ]

    for document in test_cases:
        print(document)
        with expect_failure(SyntaxError) :
            ast(document)
    

def test_typecheck_select_1():
    document = "SELECT 1 AS n"
    sql = ast(document)
    assert sql
    with ExecutionContext.cur_database.set(ABC_DATABASE_SCHEMA) :
        assert_equal(
            sql.typecheck(), 
            [Table.ColDef("n", int)]
        )

def test_typecheck_select_2():
    document = "SELECT a, b FROM A"
    sql = ast(document)
    assert sql
    with ExecutionContext.cur_database.set(ABC_DATABASE_SCHEMA) :
        assert_equal(
            sql.typecheck(), 
            [Table.ColDef("a", int), Table.ColDef("b", ("varchar", 64))]
        )

def test_typecheck_select_3():
    document = "SELECT a AS c FROM A UNION ALL SELECT c FROM B WHERE c>0;"
    sql = ast(document)
    assert sql
    with ExecutionContext.cur_database.set(ABC_DATABASE_SCHEMA) :
        assert_equal(
            sql.typecheck(), 
            [Table.ColDef("c", int)]
        )

def test_typecheck_select_4():
    document = "SELECT b FROM A WHERE a>0 GROUP BY A.b"
    sql = ast(document)
    assert sql
    with ExecutionContext.cur_database.set(ABC_DATABASE_SCHEMA) :
        assert_equal(
            sql.typecheck(), 
            [Table.ColDef("b", ("varchar", 64))]
        )

def test_typecheck_aggregation():
    valid = [
        "SELECT b FROM A WHERE a>0 GROUP BY A.b",
        "SELECT MAX(b) as m AGGREGATE FROM A WHERE a>0",
        "SELECT 1+MAX(a)-MIN(a) as range AGGREGATE FROM A",
        "SELECT DISTINCT COUNT(*) as n AGGREGATE FROM A"
    ]
    syntaxerror = [
        "SELECT b AGGREGATE FROM A GROUP BY b"
    ]
    typeerror = [
        "SELECT b AGGREGATE FROM A",
        "SELECT MAX(MAX(b)) as m AGGREGATE FROM A",
        "SELECT a FROM A GROUP BY b",
        "SELECT MAX(a) as m FROM A"
    ]
    for document in valid:
        print(document)
        sql = ast(document)
        assert sql
        with ExecutionContext.cur_database.set(ABC_DATABASE_SCHEMA) :
            sql.typecheck()
    for document in syntaxerror:
        with expect_failure(SyntaxError):
            sql = ast(document)
    for document in typeerror:
        sql = ast(document)
        assert sql
        with ExecutionContext.cur_database.set(ABC_DATABASE_SCHEMA) :
            with expect_failure(TypeError):
                sql.typecheck()

def test_typecheck_joins():
    valid = [
        "SELECT employees.eid, departments.did FROM employees, employee_departments, departments",
        "SELECT eid, did FROM employees, employee_departments, departments",
        "SELECT employees.name, managers.name AS manager_name FROM employees INNER JOIN employees AS managers ON employees.managerid = managers.eid"
    ]
    syntaxerror = [
        "SELECT * FROM (SELECT * from departments)"
    ]
    typeerror = [
        "SELECT name FROM employees, employees",
        "SELECT employees.name, managers.name FROM employees INNER JOIN employees AS managers ON employees.managerid = managers.eid"
    ]
    for document in valid:
        print(document)
        sql = ast(document)
        assert sql
        with ExecutionContext.cur_database.set(COMPANY_DATABASE_SCHEMA) :
            sql.typecheck()
    for document in syntaxerror:
        with expect_failure(SyntaxError):
            sql = ast(document)
    for document in typeerror:
        sql = ast(document)
        assert sql
        with ExecutionContext.cur_database.set(COMPANY_DATABASE_SCHEMA) :
            with expect_failure(TypeError):
                sql.typecheck()
            

def test_parse_create_table_1():
    test_cases = [
        "CREATE TABLE employees (id NUM name VARCHAR password VARCHAR(64))",
        "CREATE TABLE employees (id NUM, name VARCHAR, password VARCHAR(64))",
    ]

    for document in test_cases:
        assert ast(document) is not None

def test_typecheck_create_table_1():
    test_cases = [
        "CREATE TABLE employees (id NUM name VARCHAR password VARCHAR(64))",
        "CREATE TABLE employees (id NUM, name VARCHAR, password VARCHAR(64))",
    ]
    
    for document in test_cases:
        with ExecutionContext.cur_database.set(MockDatabaseSchemaOnly.from_tables()) :
            sql = ast(document)
            assert sql is not None
            sql.typecheck()
        with expect_failure(TypeError):
            with ExecutionContext.cur_database.set(COMPANY_DATABASE_SCHEMA) :
                sql = ast(document)
                assert sql is not None
                sql.typecheck()

def test_parse_insert_1():
    test_cases = [   
        'INSERT INTO employees VALUES (1, 2, 3), ("A", "B", "asdasdasdasdasd"), (1,2,3,4,5,6,7,8,9)'
    ]

    for document in test_cases:
        assert ast(document) is not None

def test_typecheck_insert_into_1():
    test_cases = [
        'INSERT INTO employees (eid, managerid, name) VALUES (1 2 "asd") (2 3 "sadasdasdasdasd")',
        'INSERT INTO employees (eid, managerid, name) VALUES (1, 2, "asd"), (2,3,"sadasdasdasdasd")',
        'INSERT INTO employees (managerid, eid, name) VALUES (1 2 "asd") (2 3 "sadasdasdasdasd")',
        'INSERT INTO employees (name, managerid, eid) VALUES ("asd", 2, 1)',
        'INSERT INTO employees VALUES (1 2 "asd") (2 3 "sadasdasdasdasd")',
        'INSERT INTO employees VALUES (1, 2, "asd"), (2,3,"sadasdasdasdasd")',
    ]
    
    for document in test_cases:
        with expect_failure(TypeError):
            with ExecutionContext.cur_database.set(MockDatabaseSchemaOnly.from_tables()) :
                sql = ast(document)
                assert sql is not None
                sql.typecheck()
        
        with ExecutionContext.cur_database.set(COMPANY_DATABASE_SCHEMA) :
            sql = ast(document)
            assert sql is not None
            sql.typecheck()

def test_typecheck_insert_into_2():
    typeerrors = [
        'INSERT INTO employees (eid, eid, name) VALUES (1 2 "asd") (2 3 "sadasdasdasdasd")',
        'INSERT INTO employees (eid, name) VALUES (1, 2, "asd"), (2,3,"sadasdasdasdasd")',
        'INSERT INTO employees (eid, name, managerid, asdasd) VALUES (1, 2, "asd"), (2,3,"sadasdasdasdasd")',
        'INSERT INTO employees (name, eid, managerid) VALUES (1, 2, "asd"), (2,3,"sadasdasdasdasd")',
        'INSERT INTO employees VALUES ("a" 2 "asd") (2 3 "sadasdasdasdasd")',
        'INSERT INTO employees VALUES (1, 2, "asd"), (2,"a","sadasdasdasdasd")',
        'INSERT INTO employees (eid, managerid, name) VALUES (1 2 "asd" 3) (2 3 "sadasdasdasdasd" 4 5)',
        'INSERT INTO employees (name, managerid, eid) VALUES (1, 2, "asd"), (2,3,"sadasdasdasdasd")',
    ]   
    
    for document in typeerrors:
        with expect_failure(TypeError):
            with ExecutionContext.cur_database.set(COMPANY_DATABASE_SCHEMA) :
                print(document)
                sql = ast(document)
                assert sql is not None
                sql.typecheck()



from rdbms import FilesystemDatabase, InMemoryFilesystem
def test_database_1():

    db = FilesystemDatabase(InMemoryFilesystem())

    employees = COMPANY_DATABASE_SCHEMA.get_table_by_name('employees')
    assert employees

    serializer = db.get_tuple_serializer(employees.schema)
    deserializer = db.get_tuple_deserializer(employees.schema)

    assert_equal(len(serializer((1,2,"a"))), 4+4+2+1)

    for tup in [(1,2,"a"), (100,400,"c")]:
        assert_equal(
            deserializer(serializer(tup)),
            tup
        )



"SELECT COUNT(a) FROM B" # this should fail because a is not aggregated
"SELECT COUNT(a) FROM B GROUP BY a;" # this should fail because expressions values need to be renamed
"SELECT COUNT(a) AS count_a FROM B GROUP BY a;" # this should fail because a is aggregated twice
"SELECT a FROM B;" # this should work just fine
"SELECT COUNT(a) FROM B GROUP BY b;" # this should work just fine
"SELECT b FROM B GROUP BY b;" # this should work just fine
"SELECT a FROM B GROUP BY b;" # this should fail because a is not aggregated


"SELECT a FROM B JOIN B ON b1=b2" #should fail typecheck due to an ambiguous self join


from rdbms import Filesystem, InMemoryFilesystem, OnDiskFileystem, BLOCK_SIZE

def _test_filesystem(fs:Filesystem):

    with expect_failure(FileNotFoundError):
        fs.open('a', create_new_file=False)
        
    file = fs.open('a', create_new_file=True)
    
    assert_equal(file.read_block(0), bytearray())
    
    import secrets

    # data = secrets.token_bytes(BLOCK_SIZE)
    data = b'1' * BLOCK_SIZE
    file.write_block(0, data)
    assert_equal(file.read_block(0), data)
    
    # data2 = secrets.token_bytes(BLOCK_SIZE)
    data2 = b'2' * BLOCK_SIZE
    file.write_block(100, data2)
    assert_equal(file.read_block(1), data2)

    file.write_block(0, data2)

    # print(file.read_block(0) + file.read_block(1) + file.read_block(2))

    assert_equal(file.read_block(0), data2)

    with expect_failure(ValueError):
        file.write_block(2, b'asdfiuuhasdfiuhasfediuh')

def test_memory_fs():
    mfs = InMemoryFilesystem()
    _test_filesystem(mfs)

def test_disk_fs():
    with filesystem_with_temporary_directory() as dfs :
        _test_filesystem(dfs)

@contextmanager
def filesystem_with_temporary_directory() :
    dfs = OnDiskFileystem(directory="test_data/")
    dfs.clean_directory()
    yield dfs
    dfs.clean_directory()


import os
def test_disk_filesystem_creates_directory():

    DIR = "asdasdasdasdasdas"

    try :
        os.rmdir(DIR)
    except: pass

    OnDiskFileystem(directory=DIR).open('catalog', create_new_file=True)

    os.stat(DIR)

    try :
        os.rmdir(DIR)
    except: pass
    

from rdbms import LRUCache

def test_lru_cache_linkedlist():

    cache = LRUCache[str, int](cache_size_limit=3)

    cache.set('a', 1)
    assert_equal(cache.rawget('a'), 1)
    
    cache.set('b', 2)
    cache.set('c', 3)

    # c b a
    
    assert_equal(cache.rawget('a'), 1)
    assert_equal(cache.rawget('b'), 2)
    assert_equal(cache.rawget('c'), 3)
    assert_equal(cache.rawget('d'), None)

    cache.set('a', 40)
    # a c b
    cache.set('d', 5)
    # d a c

    assert_equal(cache.rawget('a'), 40)
    assert_equal(cache.rawget('d'), 5)
    assert_equal(cache.rawget('b'), None)
    assert_equal(cache.rawget('c'), 3)

    cache.set('a', 50)
    # a d c

    assert_equal(cache.rawget('a'), 50)
    assert_equal(cache.rawget('d'), 5)
    assert_equal(cache.rawget('b'), None)
    assert_equal(cache.rawget('c'), 3)

    cache.set('b', 100)

    # b a d

    assert_equal(cache.rawget('a'), 50)
    assert_equal(cache.rawget('d'), 5)
    assert_equal(cache.rawget('b'), 100)
    assert_equal(cache.rawget('c'), None)

    assert_equal(len(cache), 3)
    assert_equal(cache.most_recently_used.prev, None) #type: ignore
    assert_equal(cache.least_recently_used.next, None) #type: ignore

    cache.check_linked_list()

def test_lru_cache_linkedlist_2():

    cache = LRUCache[str, int](cache_size_limit=64)

    cache.set('a', 1)
    cache.set('a', 2)
    cache.set('a', 3)
    cache.set('a', 4)

    assert_equal(cache.get('a'), 4)
    assert_equal(len(cache), 1)

import itertools

def test_lru_cache_linkedlist_3():


    for behaviour_sequence in itertools.permutations([('set', c) for c in 'abcd'] * 2 + [('get', c) for c in 'abcd'], 4) :
        cache = LRUCache[str, int](cache_size_limit=3)
        simulated_cache = []

        for action in behaviour_sequence :
            c = action[1]
            
            match action :
                case ('get', c) :
                    cache.get(c)
                    if c in simulated_cache :
                        simulated_cache = ([c] + [x for x in simulated_cache if x != c])[:3]
                case ('set', c) :
                    cache.set(c, ord(c))
                    simulated_cache = ([c] + [x for x in simulated_cache if x != c])[:3]

        assert_equal(len(cache), len(simulated_cache))

        cache.check_linked_list()

        cur = cache.most_recently_used
        for c in simulated_cache :
            assert cur
            assert_equal(cur.key, c)
            cur = cur.next

        cur = cache.least_recently_used
        for c in reversed(simulated_cache) :
            assert cur
            assert_equal(cur.key, c)
            cur = cur.prev



def test_lru_cache_pins():

    cache = LRUCache[str, int](cache_size_limit=3)

    cache.set('a', 1)
    cache.set('b', 2)
    cache.set('c', 3)

    assert_equal(cache.pin_count, 0)

    cache.pin('a')

    assert_equal(cache.pin_count, 1)

    # c b [a]

    cache.set('d', 4)
    # d c [a]

    assert_equal(cache.rawget('a'), 1)
    assert_equal(cache.rawget('b'), None)
    assert_equal(cache.rawget('c'), 3)
    assert_equal(cache.rawget('d'), 4)

    cache.pin('d')
    cache.set('e', 5)

    # e [d] [a]

    assert_equal(cache.pin_count, 2)

    assert_equal(cache.rawget('a'), 1)
    assert_equal(cache.rawget('b'), None)
    assert_equal(cache.rawget('c'), None)
    assert_equal(cache.rawget('d'), 4)
    assert_equal(cache.rawget('e'), 5)

    cache.pin('e')

    assert_equal(cache.pin_count, 3)

    cache.pin('e')

    assert_equal(cache.pin_count, 4)

    # [e] [d] [a]

    # pprint(cache.cache_index)
    # cache.check_linked_list()

    with expect_failure(cache.TooManyPinnedError) :
        cache.set('f', 6)

    cache.unpin('e')
    cache.unpin('a')
    cache.unpin('d')

    assert_equal(cache.pin_count, 1)

    cache.unpin('e')

    assert_equal(cache.pin_count, 0)

    with expect_failure(AssertionError) :
        cache.unpin('e')

    cache.check_linked_list()
    

def test_lru_cache_move_to_front_after_calling_get():

    cache = LRUCache[str, int](cache_size_limit=3)
    
    cache.set('a', 1)
    assert_equal(cache.rawget('a'), 1)
    
    cache.set('b', 2)
    cache.set('c', 3)

    # c b a
    
    assert_equal(cache.rawget('a'), 1)
    assert_equal(cache.rawget('b'), 2)
    assert_equal(cache.rawget('c'), 3)
    assert_equal(cache.rawget('d'), None)

    cache.set('a', 40)
    # a c b
    cache.get('b')
    assert_equal(cache.most_recently_used.key, 'b') #type: ignore
    # b a c
    cache.set('d', 5)
    # d b a

    assert_equal(cache.rawget('a'), 40)
    assert_equal(cache.rawget('d'), 5)
    assert_equal(cache.rawget('b'), 2)
    assert_equal(cache.rawget('c'), None)

from rdbms import Landlord

def test_landlord_in_memory():

    landlord = Landlord(
        fs=InMemoryFilesystem()
    )

    with landlord.lease_file('a') as f :
        pass

from rdbms import SlottedPage, DirectoryPage, PageFullException, TooBigException
import random

def test_slotted_page():

    records = [bytes(chr(x+48), encoding="utf-8") for x in range(BLOCK_SIZE // 8)]

    page = SlottedPage(bytearray())
    page.initialize(0)

    for r in records:
        page.add_record(r)

    for r1, r2 in zip(records, page.iter_records()) :
        assert_equal(r1, r2)

    page.compact()
    for r1, r2 in zip(records, page.iter_records()) :
        assert_equal(r1, r2)

    assert_equal(page.slot_count, len(records))

def test_slotted_page_insert_too_big():

    page = SlottedPage(bytearray())
    page.initialize(0)
    with expect_failure(TooBigException) :
        page.add_record(b'a' * BLOCK_SIZE * 2)
    page = SlottedPage(bytearray())
    page.initialize(0)
    with expect_failure(TooBigException) :
        page.add_record(b'a' * BLOCK_SIZE)
    page = SlottedPage(bytearray())
    page.initialize(0)
    with expect_failure(TooBigException) :
        page.add_record(b'a' * (BLOCK_SIZE - SlottedPage.HEADER_LENGTH - SlottedPage.SLOT_LENGTH + 1))

    page = SlottedPage(bytearray())
    page.initialize(0)

    page.add_record(b'a' * (BLOCK_SIZE // 2))
    with expect_failure(PageFullException) :
        page.add_record(b'a' * (BLOCK_SIZE // 2))

    assert_equal(sum(1 for x in page.iter_records()), 1)
    assert_equal(page.slot_count, 1)

def test_directory_page():

    page = DirectoryPage()
    page.initialize(0)

    max_directories = (BLOCK_SIZE - DirectoryPage.HEADER_SIZE) // DirectoryPage.ENTRY_LENGTH

    for i in range(max_directories) :
        assert_equal(page.entry_count, i)
        page.append(i, i*10)

    for i, (id, free_space) in enumerate(page.iter_pages()) :
        assert_equal(id, i)
        assert_equal(free_space, i * 10)

    assert_equal(page.entry_count, max_directories)
    assert_equal(page.next_dir_page, None)

    with expect_failure(PageFullException) :
        page.append(100,100)

    assert_equal(page.entry_count, max_directories)
    assert_equal(page.next_dir_page, None)

def test_directory_page_no_data_loss():

    page = DirectoryPage()
    page.initialize(0)

    max_directories = (BLOCK_SIZE - DirectoryPage.HEADER_SIZE) // DirectoryPage.ENTRY_LENGTH

    for i in range(max_directories) :
        assert_equal(page.entry_count, i)
        page.append(2 ** 32 - 1, 2 ** 16 - 1)

    for id, free_space in page.iter_pages() :
        assert_equal(id, 2 ** 32 - 1)
        assert_equal(free_space, 2 ** 16 - 1)

    assert_equal(page.entry_count, max_directories)
    assert_equal(page.next_dir_page, None)

    with expect_failure(PageFullException) :
        page.append(100,100)

    assert_equal(page.entry_count, max_directories)
    assert_equal(page.next_dir_page, None)


from rdbms import HeapDatastore

def test_landlord():

    landlord = Landlord(
        fs=InMemoryFilesystem()
    )

    with landlord.lease_file('a') as file :
        assert file is not None

def test_heap_datastore_doesnt_explode():

    landlord = Landlord(
        fs=InMemoryFilesystem()
    )

    with landlord.lease_file('a') as f :
        heap = HeapDatastore(f)
        heap.add_record(b'asdasdasdasd')
        assert_equal(next(heap.iter_records()), b'asdasdasdasd')

def test_heap_datastore_read_and_write():

    landlord = Landlord(
        fs=InMemoryFilesystem()
    )

    records = [
        bytes(c, encoding="utf-8") * random.randint(10, 30)
        for c in '0123456789'
    ] * 200

    expected_set = set(records)

    with landlord.lease_file('a') as file:
        heap = HeapDatastore(file)

        for record in records :
            heap.add_record(record)
        
        records_from_heap = set(heap.iter_records())

        assert_equal(records_from_heap, expected_set)
    

def test_heap_datastore_add_records():

    landlord = Landlord(
        fs=InMemoryFilesystem()
    )

    records = [
        bytes(c, encoding="utf-8") * random.randint(2, 30)
        for c in '0123456789'
    ] * 2000

    expected_set = set(records)

    with landlord.lease_file('a') as file:
        heap = HeapDatastore(file)

        heap.add_records(records)
        records_from_heap = set(heap.iter_records())

        assert_equal(records_from_heap, expected_set)
    
def test_heap_datastore_too_big():

    landlord = Landlord(InMemoryFilesystem())

    with expect_failure(TooBigException) :
        with landlord.lease_file('a') as file :
            heap = HeapDatastore(file)

            heap.add_record(b' ' * BLOCK_SIZE)

from rdbms import RelationalAlgebra, Expr, SQL
import rdbms
def test_relational_basic():

    documents = [
        "SELECT name FROM employees WHERE managerid=2;",
        "SELECT MAX(eid) AS maxid AGGREGATE FROM employees;",
        "SELECT MAX(salary) AS maxsalary FROM employees GROUP BY managerid;",
        "SELECT MAX(employees.salary) AS maxsalary, COUNT(*) AS n FROM employees JOIN employees AS managers ON employees.managerid=managers.eid GROUP BY employees.managerid HAVING MIN(employees.salary)>10000;"
    ]

    for document in documents:
        with ExecutionContext.cur_database.set(COMPANY_DATABASE_SCHEMA_2) :
            print(document)

            sql = ast(document)
            assert sql
            sql.typecheck()
            root = sql.create_action()

            assert isinstance(root, RelationalAlgebra.ComputeProjectRename)

            pprint(root)

            pprint(root.schema())


def test_database_create_and_read_tables():

    with filesystem_with_temporary_directory() as dfs:
        for fs in [InMemoryFilesystem(), dfs] :
            db = FilesystemDatabase(fs)

            table_a = Table('a', [Table.ColDef('col', ('varchar', 64))])
            db.create_table(table_a)
            assert_equal(db.get_table_by_name('a'), table_a)
            assert_equal(db.get_table_by_name('b'), None)
            assert_equal(db.get_table_by_name('catalog'), None)

            with expect_failure(TypeError) :
                db.create_table(Table('catalog', []))

            with expect_failure(TypeError):
                db.create_table(table_a)

from rdbms import Database
def test_database_create_and_write_tuples():

    with filesystem_with_temporary_directory() as dfs:
        for fs in [InMemoryFilesystem(), dfs] :
            db = FilesystemDatabase(fs)

            table_a = Table('a', [Table.ColDef('s', ('varchar', 64))])
            db.create_table(table_a)
            rows = [('asdasdasdasd',), ('sdfrgshdfguihsdf',), ('sdrguihe rst9iy4triufg hu',)]
            db.write_rows_to_table('a', rows, table_a.schema)

            assert_equal(set(db.read_rows_from_table('a', table_a.schema)), set(rows))


def unoptimized_plan(query: str):

    print(query)
    sql = ast(query)
    assert sql
    sql.typecheck()
    action = sql.create_action()
    plan = action.to_executable()
    pprint(action)

    return plan

def test_database_e2e_simple():

    with filesystem_with_temporary_directory() as dfs:
        db = FilesystemDatabase(dfs)
        with ExecutionContext.cur_database.set(db):
            unoptimized_plan('CREATE TABLE abc (a NUM, b NUM, c VARCHAR(64))').eval()
            unoptimized_plan('INSERT INTO abc (a,b,c) VALUES (1 2 "asdasdasdasd") (2 3 "12345")').eval()
            result = unoptimized_plan('SELECT a,b,c FROM abc;').eval()

            pprint(result)

from rdbms import LinearDatastore
def test_linear_datastore():

    with filesystem_with_temporary_directory() as fs :
        landlord = Landlord(fs)

        records = [
            bytes(c, encoding="utf-8") * random.randint(10, 30)
            for c in '0123456789'
        ] * 180

        with landlord.lease_file('asdasdasdasd') as tempfile :
            datastore = LinearDatastore(tempfile)

            datastore.ovewrite_records(records)

            assert_equal(list(datastore.iter_records()), records)

        records = records[:len(records)//2]

        with landlord.lease_file('asdasdasdasd') as tempfile :
            datastore = LinearDatastore(tempfile)

            datastore.ovewrite_records(records)

            assert_equal(list(datastore.iter_records()), records)

# regression test to make sure files get unpinned
def test_open_lots_of_files():
    with filesystem_with_temporary_directory() as fs :
        landlord = Landlord(fs)

        for filename in 'abcdefghujklmnop': 
            with landlord.lease_file(filename) as f :
                f.write_page(0, b'a' * BLOCK_SIZE)

        assert_equal(landlord.file_cache.pin_count, 0)
        assert_equal(landlord.page_cache.pin_count, 0)



def test_plan_lots_of_documents():
    return
    test_cases_abc = [
        "SELECT b FROM A WHERE a>0 GROUP BY A.b",
        "SELECT MAX(b) as m AGGREGATE FROM A WHERE a>0",
        "SELECT 1+MAX(a)-MIN(a) as range AGGREGATE FROM A",
        "SELECT COUNT(*) as n AGGREGATE FROM A ORDER BY COUNT(*)",
    ]
    
    test_cases_emp = [
        

        "SELECT employees.eid, departments.did FROM employees, employee_departments, departments",
        "SELECT eid, did FROM employees, employee_departments, departments",
        "SELECT employees.name, managers.name AS manager_name FROM employees INNER JOIN employees AS managers ON employees.managerid = managers.eid",

        'INSERT INTO employees (eid, managerid, name) VALUES (1 2 "asd") (2 3 "sadasdasdasdasd")',
        'INSERT INTO employees (eid, managerid, name) VALUES (1, 2, "asd"), (2,3,"sadasdasdasdasd")',
        'INSERT INTO employees (managerid, eid, name) VALUES (1 2 "asd") (2 3 "sadasdasdasdasd")',
        'INSERT INTO employees (name, managerid, eid) VALUES ("asd", 2, 1)',
        'INSERT INTO employees VALUES (1 2 "asd") (2 3 "sadasdasdasdasd")',
        'INSERT INTO employees VALUES (1, 2, "asd"), (2,3,"sadasdasdasdasd")',
    ]
    
    for document in test_cases_abc:
        print(document)
        with ExecutionContext.cur_database.set(ABC_DATABASE_SCHEMA) :
            plan = unoptimized_plan(document)
            plan.eval()

    for document in test_cases_emp:
        print(document)
        with ExecutionContext.cur_database.set(COMPANY_DATABASE_SCHEMA) :
            plan = unoptimized_plan(document)
            plan.eval()

import secrets
def test_temp_store():
    with filesystem_with_temporary_directory() as fs :
        db = FilesystemDatabase(fs)

        schema = [Table.ColDef('a', int), Table.ColDef('b', ('varchar', 64))]

        tuples = [(random.randint(0,10000), secrets.token_urlsafe(24)) for x in range(1000)]

        temporary_store = db.make_temporary_store(tuples, schema)
        assert_equal (db.landlord.page_cache.pin_count, 0)
        assert_equal (db.landlord.file_cache.pin_count, 0)

        assert_equal(list(temporary_store.retrieve_rows()), tuples)

def test_temp_store_100_integers():
    with filesystem_with_temporary_directory() as fs :
        db = FilesystemDatabase(fs)

        schema = [Table.ColDef('a', int)]

        tuples = [(x,) for x in range(100)]

        temporary_store = db.make_temporary_store(tuples, schema)
        assert_equal (db.landlord.page_cache.pin_count, 0)
        assert_equal (db.landlord.file_cache.pin_count, 0)

        assert_equal(list(temporary_store.retrieve_rows()), tuples)

def test_sorting_small():

    with filesystem_with_temporary_directory() as dfs:
        db = FilesystemDatabase(dfs)
        with ExecutionContext.cur_database.set(db):
            unoptimized_plan('CREATE TABLE abc (a NUM, b NUM, c VARCHAR(64))').eval()
            
            unoptimized_plan('INSERT INTO abc (a,b,c) VALUES (1 2 "e") (2 0 "z") (3 3 "c")').eval()
            
            result1 = unoptimized_plan('SELECT a,b,c FROM abc ORDER BY a;').eval()
            assert_equal(result1, [(1,2,"e"), (2,0,"z"), (3,3,"c")])
            result1 = unoptimized_plan('SELECT a,b,c FROM abc ORDER BY a DESC;').eval()
            assert_equal(result1, list(reversed([(1,2,"e"), (2,0,"z"), (3,3,"c")])))

def test_sorting_big_one_col():

    with filesystem_with_temporary_directory() as dfs:
        db = FilesystemDatabase(dfs)
        with ExecutionContext.cur_database.set(db):
            with ExecutionContext.memory_budget_tuples.set(45):

                unoptimized_plan('CREATE TABLE onecol (a NUM)').eval()
                data = [150-x for x in range(150)]
                unoptimized_plan(f'INSERT INTO onecol (a) VALUES {' '.join([f'({x})' for x in data])}').eval()
                
                result1 = unoptimized_plan('SELECT a FROM onecol ORDER BY a ASC;').eval()
                assert_equal(result1, sorted((x,) for x in data))
                
                # regression test that no temporary files are left open
                assert_equal(
                    next((x for x in os.listdir(dfs.directory) if 'temp' in x), None),
                    None
                )

def test_iterator_merge_implementation():

    with filesystem_with_temporary_directory() as dfs:
        db = FilesystemDatabase(dfs)
        with ExecutionContext.cur_database.set(db):
            
                data = [(x,) for x in range(5)]
                data2 = [(x,) for x in range(5,10)]
                
                sort = rdbms.Executor.Sort(
                    source=rdbms.Executor.OneEmptyRow(),
                    source_schema=[Table.ColDef('', int)],
                    by=[SQL.Select.OrderByItem(order='ASC', expr=SQL.Attribute('', baked_index=0))]
                )

                assert_equal(
                    list(sort.merge(data, data2)),
                    sorted(data+data2)
                )


def test_aggregation():

    with filesystem_with_temporary_directory() as dfs:
        db = FilesystemDatabase(dfs)
        with ExecutionContext.cur_database.set(db):
            with ExecutionContext.memory_budget_tuples.set(45):

                unoptimized_plan('CREATE TABLE abc (a NUM, b NUM, c VARCHAR(64))').eval()
                unoptimized_plan('INSERT INTO abc (a,b,c) VALUES (1 2 "z") (2 0 "z") (3 3 "c")').eval()
                
                result = unoptimized_plan('SELECT COUNT(a) as a1, COUNT(*) as a2 AGGREGATE FROM abc').eval()
                assert_equal(result[0], (3, 3))

                result = unoptimized_plan('SELECT MAX(a) as a_max, MIN(a) as a_min AGGREGATE FROM abc').eval()
                assert_equal(result[0], (3, 1))

                result = unoptimized_plan('SELECT MAX(b) as b_max, MIN(b) as b_min AGGREGATE FROM abc').eval()
                assert_equal(result[0], (3, 0))

                result = unoptimized_plan('SELECT MAX(c) as c_max, MIN(c) as c_min AGGREGATE FROM abc').eval()
                assert_equal(result[0], ("z", "c"))

                result = unoptimized_plan('SELECT MAX(a) as a_max, MIN(a) as a_min AGGREGATE FROM abc WHERE a<3').eval()
                assert_equal(result[0], (2, 1))

                result = unoptimized_plan('SELECT AVG(a) as a_avg, AVG(b) as b_avg AGGREGATE FROM abc').eval()
                assert_equal(result[0], (2, 5/3))

                with expect_failure(TypeError):
                    unoptimized_plan('SELECT AVG(c) as c_avg AGGREGATE FROM abc').eval()

                result = unoptimized_plan('SELECT AVG(a) as a_avg, c FROM abc GROUP BY c').eval()
                assert_equal(set(result), set([(3/2, "z"), (3, "c")]))


def test_this_specific_aggregation_guy():
    valid = [
        # "SELECT b FROM A WHERE a>0 GROUP BY A.b",
        "SELECT MAX(b) as m AGGREGATE FROM A WHERE a>0",
        # "SELECT 1+MAX(a)-MIN(a) as range AGGREGATE FROM A",
    ]

    for document in valid:
        print(document)
        sql = ast(document)
        assert sql
        with ExecutionContext.cur_database.set(ABC_DATABASE_SCHEMA) :
            sql.typecheck()

# test_this_specific_aggregation_guy()
test_aggregation()
quit()

# test runner
if __name__ == "__main__":
    all_tests = [(key, value) for key, value in locals().items() if key.startswith('test')]

    for name, t in all_tests :
        try:
            t()
            print(f'test passed: {name}')
        except BaseException as e:
            print(f'(!) test failed: {name}')
            print(type(e), e)
            raise e 