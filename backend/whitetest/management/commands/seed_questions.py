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


class Command(BaseCommand):
    help = 'Adds the 20 PCAP white test questions (can be run again without duplicates).'

    def handle(self, *args, **options):
        cert = Certification.objects.filter(code='PCAP').first()
        if cert is None:
            self.stdout.write('PCAP certification not found: run seed_courses first. Nothing added.')
            return
        created = 0
        for text, a, b, c, d, correct in PCAP_QUESTIONS:
            _, was_created = Question.objects.get_or_create(
                certification=cert, text=text,
                defaults={'choice_a': a, 'choice_b': b, 'choice_c': c, 'choice_d': d, 'correct': correct},
            )
            created += was_created
        self.stdout.write(self.style.SUCCESS(f'{created} PCAP question(s) added.'))
