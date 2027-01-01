import os, sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from evals.digits import digits, lost
from evals.real_words import at, drop_in, stt, typed
from waitfor.enough import state
@pytest.mark.parametrize('kind,text,want', [      # as nemotron, parakeet and kroko wrote real answers
    ('address', 'My address is 606 Main Street. That\'s in Harper Valley, Oregon. And my zoop code is 68919', 'complete'), ('phone number', 'My phone number is 712-551-8570', 'complete'),
    ('phone number', 'My phone number is Seven, one, two. Five Fight one. Eight Bye. Seven, zero.', 'hold'), ('phone number', 'It\'s nine eight eight, one eight, two nine three two', 'hold'),
    ('address', 'My address is 733. First Street Forest Ranch? Oregon. 40779', 'complete'), ('zip code', 'Six two seven. Two seven.', 'complete'), ('address', '733 First Street, Forest Ranch, Oregon, 4077', 'hold')])
def test_as_written(kind, text, want): assert state(kind, text) == want
@pytest.mark.parametrize('h,x,k', [('8844', '8844', 'same'), ('8844', '884', 'one of a pair'), ('8844', '84', 'one of a pair'), ('8841', '881', 'short'), ('884', '8844', 'long'), ('884', '894', 'wrong digit'), ('123', '13', 'short')])
def test_lost(h, x, k): assert lost(h, x) == k
def test_digits(): assert digits('five to zero, seven') == '5207'
def turn(kind='address', ask='what is your address'): return dict(id='a', kind=kind, ask=ask, segs=[dict(a=0, b=2., w=['733']), dict(a=4, b=6., w=['x'])])
def wait(words, sure=True, kind='address', j=1): return drop_in(lambda *_: .3, lambda *_: sure, lambda t: words)(turn(kind), j, 0, .49)
A = '733 First Street Oregon 40779'
def test_waits(): assert [wait([(6.4, A)]), wait([(6.4, '733')]), wait([(6.4, '733')], False), wait([]), wait([(6.4, '733')], kind='name')] == [.5, 2.5, 4., .5, .5]
def test_late_digit(): assert wait([(6.4, '733 First Street Oregon 4077'), (6.9, A)]) == pytest.approx(.9)
def test_digit_after_the_hold_is_too_late(): assert wait([(6.4, '733'), (8.9, A)]) == 2.5
def test_no_peeking(): assert at([(1, 'a'), (3, 'b')], 2) == 'a' and at([(1, 'a')], .5) == ''
def test_parakeet_adds_up(): assert stt('parakeet', {'a': [[1.25, 'x'], [2.25, 'y']]})(turn()) == [(1.5, 'x'), (2.5, 'x y')] and stt('kroko', {'a': [[1, 'x']]})(turn()) == [[1, 'x']]
def test_typed(): assert [a for a, _ in typed(turn())] == [2.5, 6.5]
