import os, sys, pytest; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from waitfor.enough import address, phone, runs, state, zip_code
from waitfor.questions import asked
YES = {phone: ['four two five five zero seven seven five six one', '(425) 507-7561', '1 425 507 7561', '+1 (425) 507-7561', "it's four two five um five zero seven uh seven five six one", '425 507 7561 ext 204', 'eight hundred five five five one two one two',
               'four two five double five one triple two zero', 'four two five for two too three o eight nine', 'four two five five zero seven seventy five sixty one', '425 507 no sorry 425 508 7561', 'five one two yeah five five five one two one two', '425 507 425 507 7561', '425 507 7561 425 507 7561'],
       address: ['seven three three first street forest ranch oregon four zero seven seven nine', '733 First Street, Forest Ranch, OR 40779.', 'nine three first street and the zip code is two three seven eight two', 'five eighteen main street oregon forty two five oh one',
                 'nine main street california three one five to seven', '733 First Street, Forest Ranch, OR 40779-1234', '733 First St, Forest Ranch, OR 40779 apt 4B', '12345 Main St Dallas TX 75001', 'twelve hundred main street oregon nine seven two double oh', '5 Oak Street Dallas Texas seven five two hundred', "733 First Street, Forest Ranch, Oregon 40779 that's my home"],
       zip_code: ['40779', 'nine eight six two one', 'it is 40779', '40779-1234']}
NO = {phone: ['', 'four two five five zero seven', 'three seven two ten six nine seven one', '+1 425 507 756', '1 425 507 756', '425 507 425 507 7', "425 507 that's 425 507 7", 'four two five five zero seven seventy five sixty', 'I have 2 numbers 425 507 756', 'I am 65 years 425 507 75', 'extension 204 at 425 507 7', "425 507 7561 that's wrong", 'one four two five five zero seven seven five six', 'i was born in 1985 and my number is 425 507', '425 507 75 sorry 425 507', 'four two five five oh seven no wait five oh eight seven',
              '+44 20 7946 0958', '0425 507 756', 'i want to talk to someone for a minute', 'eight hundred five five five'],
      address: ['', 'um', '733 First Street', 'seven three three first street forest ranch oregon four zero seven', 'one two three four five', '12345 main', 'one second let me get it 12345 Washington', '1 second let me get it ok 12345 Main Street', '500 Washington Ave #20500', '500 Texas Street, lot 12345', '12 Oak Street, or 12345 Oak Street', '12 Main Street Portland Oregon nine seven two twenty', '1200 Main Street, Apartment 10234', 'nine three first street apartment one two three four five', 'five oak street unit two three four one two', 'I moved from 12 Oak street to 10455',
                '4 First Street, Highway 10 20 30', '733 First Street, Forest Ranch, OR 40779-12', '733 First Street, Forest Ranch, OR 40779 no wait', 'nine eight six two one'],
      zip_code: ['', 'nine eight six', '407 79 wait', 'why']}
@pytest.mark.parametrize('f,t', [(f, t) for f, ts in YES.items() for t in ts])
def test_whole(f, t): assert f(t), runs(t)
@pytest.mark.parametrize('f,t', [(f, t) for f, ts in NO.items() for t in ts])
def test_not_yet(f, t): assert not f(t), runs(t)
@pytest.mark.parametrize('t,d', [('forty two', '42'), ('forty two five oh one', '42501'), ('twenty', '20'), ('double five', '55'), ('nineteen oh four', '1904'), ('to', None), ('twenty zero', '200')])
def test_digits(t, d): assert (runs(t) or [(None,)])[0][0] == d
def test_state(): assert [state('address', t) for t in ('I gave you one', '733', '733 First Street Oregon 40779')] == ['normal', 'hold', 'complete'] and state('address', '733 First Street Oregon 40779', {}) == 'hold'
ASKED = {'address': ['What is your address?', 'Sure. Where should we ship it?', 'Where do you live?', 'Can I get the address with the zip code?', 'Please tell me your address.', 'Your address, please.', 'Okay, and your address.', 'Go ahead with your address.', 'Where are you located?', 'Where should the driver pick you up?', 'Can I get your address, Dr. Smith?'],
    'phone number': ['Can I have your phone number, please?', "What's the best number to reach you?", 'What number should we call?', "What's your number?", "What's your phone number? Is it a cell?", 'Can I get your phone number and email address?', 'Can I have your phone number and date of birth?', "What's your phone number, please, and what day works for you?"],
    'zip code': ['And the zip code?', 'Can you repeat the zip code?'], 'again': ['Could you repeat that?', 'Sorry, I didn\u2019t catch that.'], 'more': ['Take your time.', 'Are you still there?', 'Okay, 425 507, and then?', 'Mm-hmm.', 'Okay.'],
    None: ['What is your email address?', 'What is your e-mail address?', 'What is your IP address?', "Thanks, I've updated your address.", "I'll send it to the address on file. Do you want a receipt?", "To verify your address, what's your date of birth?", 'What is your account number?', 'What are the last four of your phone number?', 'How can I help you?', '',
           'How should I address you?', 'How can I address your concern today?', 'How many people are at that address?', 'What time should we arrive at that address?', 'Would you like our phone number?', 'Would you like to book again?']}
@pytest.mark.parametrize('line,kind', [(l, k) for k, v in ASKED.items() for l in v])
def test_asked(line, kind): assert asked(line) == kind
from waitfor.enough import one_short
@pytest.mark.parametrize('kind,text,want', [('phone number', 'it is four two five five zero seven seven five six', True), ('phone number', '(425) 507-756', True), ('phone number', '1 425 507 756', True), ('phone number', '425 507 75', False),
    ('phone number', '425 507 7561', False), ('phone number', '', False), ('phone number', 'why', False), ('phone number', '425 507 756 no wait', False), ('address', '733 First Street, Forest Ranch, Oregon 4077', True), ('address', '733 First Street, Forest Ranch, Oregon four zero seven seven', True),
    ('address', '733 First Street', False), ('address', '73 First Street, Forest Ranch, Oregon 40779', False), ('address', '1200 Main Street, Apartment 1023', False), ('zip code', '4077', True), ('zip code', '407', False)])
def test_one_short(kind, text, want): assert one_short(kind, text) == want
def test_one_short_with_your_own_rule(): assert one_short('pin', '12 3', {'pin': lambda t: len(''.join(c for c in t if c.isdigit())) == 4}) and not one_short('pin', '12 3', {})
