from django.core.management.base import BaseCommand

from courses.models import Certification
from whitetest.models import Question

# (texte, A, B, C, D, bonne réponse)
# Les 5 premières viennent de white-test-pcap.txt, les 15 suivantes sont de niveau débutant PCAP.
PCAP_QUESTIONS = [
    ('What is the correct way to print "Hello" in Python?',
     'echo("Hello")', 'print("Hello")', 'printf("Hello")', 'show("Hello")', 'B'),
    ('Which symbol is used for comments in Python?',
     '//', '<!-- -->', '#', '**', 'C'),
    ('What is the result of 2 + 3 in Python?',
     '5', '23', '6', 'Error', 'A'),
    ('Which data type is used for text in Python?',
     'int', 'float', 'str', 'bool', 'C'),
    ('Which keyword is used to create a function in Python?',
     'func', 'define', 'function', 'def', 'D'),
    ('What is the result of 7 // 2 in Python?',
     '3', '3.5', '4', '1', 'A'),
    ('What is the result of 2 ** 3 in Python?',
     '6', '5', '8', '9', 'C'),
    ('Which function returns the number of items in a list?',
     'size()', 'count()', 'length()', 'len()', 'D'),
    ('Which of these is a valid list in Python?',
     '[1, 2, 3]', '(1, 2, 3)', '{1, 2, 3}', '<1, 2, 3>', 'A'),
    ('What does the expression 10 % 3 return?',
     '3', '1', '0', '3.33', 'B'),
    ('Which keyword is used to start a loop that repeats over a sequence?',
     'repeat', 'loop', 'for', 'each', 'C'),
    ('What is the type of the value True in Python?',
     'int', 'str', 'float', 'bool', 'D'),
    ('Which statement is used to make a decision in Python?',
     'if', 'switch', 'when', 'choose', 'A'),
    ('What does input() return?',
     'An int', 'A str', 'A float', 'A bool', 'B'),
    ('How do you get the first item of a list called items?',
     'items[1]', 'items.first()', 'items[0]', 'items(0)', 'C'),
    ('Which function converts the string "42" to an integer?',
     'str("42")', 'int("42")', 'float("42")', 'num("42")', 'B'),
    ('What does "Py" + "thon" produce?',
     'Py thon', 'Error', 'Py+thon', 'Python', 'D'),
    ('Which method adds an item at the end of a list?',
     'append()', 'add()', 'push()', 'insert_end()', 'A'),
    ('What is the result of len("abc")?',
     '2', '3', '4', 'Error', 'B'),
    ('Which keyword is used to import a module?',
     'include', 'using', 'import', 'require', 'C'),
]


# Niveau PCEP (entrée) : littéraux, opérateurs, types, boucles, listes, fonctions, exceptions.
# Réponses vérifiées en exécutant chaque expression avec Python 3.
PCEP_QUESTIONS = [
    ('What is the output of print(2 + 3 * 4)?',
     '20', '14', '24', '9', 'B'),
    ('What is the result of 10 / 4 in Python 3?',
     '2', '2.5', '3', '2.25', 'B'),
    ('What is the value of the octal literal 0o10?',
     '10', '8', '2', '16', 'B'),
    ('Which of these is NOT a valid variable name?',
     'my_var', '_count', '2nd_value', 'value2', 'C'),
    ('What does print(type(3.0)) display?',
     "<class 'int'>", "<class 'float'>", "<class 'str'>", "<class 'double'>", 'B'),
    ('What is the result of 2 ** 3 ** 2?',
     '64', '512', '36', '18', 'B'),
    ('What does print("ab" * 3) display?',
     'ab3', 'ababab', 'aaabbb', 'Error', 'B'),
    ('What is the value of 5 & 3 (bitwise AND)?',
     '1', '7', '8', '2', 'A'),
    ('What is the value of 6 | 3 (bitwise OR)?',
     '7', '2', '9', '5', 'A'),
    ('How many numbers does for i in range(2, 8, 2): print(i) print?',
     '6', '4', '3', '8', 'C'),
    ('What does break do inside a loop?',
     'Skips to the next iteration', 'Exits the loop immediately', 'Restarts the loop', 'Stops the whole program', 'B'),
    ('x = [1, 2, 3]; x.append(4). What is len(x)?',
     '3', '4', '5', 'Error', 'B'),
    ('my_list = [10, 20, 30]. What is my_list[-1]?',
     '10', '20', '30', 'Error', 'C'),
    ('Which of these types cannot be changed after it is created?',
     'list', 'dict', 'tuple', 'set', 'C'),
    ('What is the output of print(int("7") + 3)?',
     '73', '10', 'Error', '7.3', 'B'),
    ('What is the value of not (True and False)?',
     'True', 'False', 'None', 'Error', 'A'),
    ('What does a function return if it has no return statement?',
     '0', 'False', 'None', 'An empty string', 'C'),
    ('d = {"a": 1, "b": 2}. What is d["b"]?',
     '1', '2', '"b"', 'KeyError', 'B'),
    ('Which exception is raised by 1 / 0?',
     'ValueError', 'TypeError', 'ZeroDivisionError', 'IndexError', 'C'),
    ('What is the output of print(11 % 4, 11 // 4)?',
     '3 2', '2 3', '3 2.75', '2.75 3', 'A'),
]

QUESTIONS = {'PCAP': PCAP_QUESTIONS, 'PCEP': PCEP_QUESTIONS}


class Command(BaseCommand):
    help = 'Adds the 20 PCAP and 20 PCEP white test questions (can be run again without duplicates).'

    def handle(self, *args, **options):
        for code, questions in QUESTIONS.items():
            cert = Certification.objects.filter(code=code).first()
            if cert is None:
                self.stdout.write(f'{code} certification not found: run seed_courses first. Nothing added.')
                continue
            created = 0
            for text, a, b, c, d, correct in questions:
                _, was_created = Question.objects.get_or_create(
                    certification=cert, text=text,
                    defaults={'choice_a': a, 'choice_b': b, 'choice_c': c, 'choice_d': d, 'correct': correct},
                )
                created += was_created
            self.stdout.write(self.style.SUCCESS(f'{created} {code} question(s) added.'))
