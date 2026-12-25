"""Call-opening scripts per category. DEV and HELDOUT phrasings are separate lists."""
NAMES = ["Jordan", "Priya", "Marcus", "Elena", "Sam", "Wei", "Fatima", "Diego", "Hannah", "Kofi", "Lena", "Omar"]
NAMES_HO = ["Ravi", "Greta", "Tomas", "Aisha", "Noah", "Mina"]

DEV = {
 "human": [
   ["Hello?"], ["Hi, this is {n}."], ["Hello, {n} speaking."], ["Yeah, hello?"], ["Hi."],
   ["Hello?", "<pause>", "Hello?"], ["{n} here, who's this?"], ["Hello, good afternoon."],
 ],
 "vm": [
   ["Hi, you've reached {n}.", "I can't take your call right now.", "Please leave a message after the tone."],
   ["Hey, it's {n}.", "Leave me a message and I'll get back to you."],
   ["You've reached the voicemail of {n}.", "Please leave your name, number, and a brief message."],
   ["The person you are calling,", "<name>", "is not available.", "At the tone, please record your message.",
    "When you have finished recording, you may hang up."],
   ["Hi, this is {n}.", "Sorry I missed you.", "Leave a message."],
   ["Your call has been forwarded to an automatic voice message system.", "<name>", "is not available.",
    "At the tone, please record your message."],
 ],
 "unavailable": [
   ["<sit>", "The number you have dialed is not in service.", "Please check the number and dial again."],
   ["<sit>", "We're sorry, your call cannot be completed as dialed."],
   ["The mailbox is full and cannot accept any messages at this time.", "Goodbye."],
   ["<sit>", "The number you have reached has been disconnected."],
 ],
}
HELDOUT = {
 "human": [
   ["Hello, who is this?"], ["Yes?"], ["{n}."], ["Hi there.", "<pause>", "Hello? Anyone there?"],
   ["Good morning, this is {n}."],
 ],
 "vm": [
   ["Hello, you have reached {n}'s phone.", "I'm away at the moment.", "Leave a message at the beep."],
   ["This is {n}.", "Text me instead, or leave a voicemail."],
   ["The wireless customer you are calling", "is not available.", "Please leave a message after the tone."],
   ["Thanks for calling.", "Nobody is available to take your call.", "Please leave a message."],
 ],
 "unavailable": [
   ["<sit>", "The number you are trying to reach is no longer in service."],
   ["<sit>", "All circuits are busy now.", "Please try your call again later."],
   ["Sorry, the subscriber's mailbox is full.", "Goodbye."],
 ],
}

# HELD-OUT 3 (Dec 18, 3:35 AM, final test): new phrasings written after the review found the v1 keyword rules held
# held-out phrases. No rule was written from these. Voices: two Piper voices outside libritts_r (alan en_GB, amy en_US).
NAMES_HO3 = ["Callum", "Ines", "Yusuf", "Bea"]
HELDOUT3 = {
 "human": [["Hiya?"], ["Hello, {n}."], ["Yep, go ahead."], ["Hello?", "<pause>", "Can you hear me?"], ["Mm, hello."]],
 "vm": [
   ["You're through to {n}.", "Sorry I can't answer.", "Speak after the tone."],
   ["{n} here.", "I'll ring you back, just say what it's about."],
   ["Welcome to the messaging service for", "<name>", "Record after the beep, then hang up."],
   ["Hi, it's {n}, I'm out right now.", "Drop me a message."],
 ],
 "unavailable": [
   ["<sit>", "This number has been changed or is no longer active."],
   ["<sit>", "The person you are calling cannot accept calls at this time."],
   ["Sorry, this voice mailbox has not been set up yet.", "Goodbye."],
 ],
}
