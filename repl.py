from rdbms import tokenizer, Recognizer, Parser, SqlTreeReducer, FilesystemDatabase, OnDiskFileystem, ExecutionContext

from typing import Literal

from pprint import pprint

mode:Literal['parsetree']|Literal['sql']|Literal['query']|Literal['tokenize']|Literal['ra']|Literal['plan'] = 'query'

db = FilesystemDatabase(OnDiskFileystem())
with ExecutionContext.cur_database.set(db):
    
    while True :
        print()
        user_input = input(f' {mode} > ')

        try :

            document = list(tokenizer(user_input))
            
            match document :
                case [(_, 'mode', _)]:
                    print('available modes: ', ', '.join(['parsetree', 'sql', 'query', 'tokenize','ra','plan']))
                    continue
                case [(_, 'mode', _), (_, ('parsetree' | 'sql' | 'query' | 'tokenize' | 'ra' | 'plan') as newmode, _)] :
                    mode = newmode
                    continue
            
            if mode == 'tokenize' :
                pprint(document, width=50)
                continue
            
            recognizer = Recognizer(
                document=document,
                real_string_input=user_input
            )
            recognizer.earley_recognize()

            parsetree = Parser(document=document, items=recognizer.state_sets).create_tree()

            if mode == 'parsetree' :
                parsetree.prettyprint()
                continue

            ast = SqlTreeReducer().ast(parsetree)
            if not ast :
                print('what')
                continue

            if mode == 'sql' :
                pprint(ast)
                continue

            action = ast.create_action()

            if mode == 'ra' :
                pprint(action)
                continue

            plan = action.to_executable()

            if mode == 'plan':
                pprint(plan)
                continue

            plan.eval_repl()

        except (SyntaxError, TypeError, ValueError, NameError) as e :
            print(f"({e.__class__.__name__}) {str(e)}")
        except KeyboardInterrupt :
            return
