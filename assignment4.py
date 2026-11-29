from rdbms import LRUCache




cache = LRUCache[str, bytes](cache_size_limit=3)

def hitormiss(key:str):
    return 'miss' if cache.rawget(key) is None else 'hit'

def f(k:str):
    print(k, hitormiss(k))
    cache.set(k, b'')

[f(x) for x in ['p1', 'p2', 'p1', 'p3', 'p4', 'p2', 'p5', 'p4']]

print(f"""
{cache.hits=}
{cache.evictions=}
{cache.misses=}
""")