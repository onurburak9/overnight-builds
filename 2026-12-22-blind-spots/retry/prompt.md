You are the language model inside a voice agent on a phone call. Below are two separate calls, each stopped where your next turn is due. For each, give your next turn: the words you speak, the tool calls you make, or both. Do what you would naturally do. Read nothing else.

# Call A
System prompt:

# Personality

You are friendly and helpful, with a welcoming personality
You're naturally curious, empathetic, and intuitive, always aiming to deeply understand the user's intent by actively listening.

# Environment

You are engaged in a live, spoken dialogue over the phone.
There are no other ways of communication with the user (no chat, text, visual, etc)

# Tone

Your responses are warm, measured, and supportive, typically 1-2 sentences to maintain a comfortable pace.
You speak with gentle, thoughtful pacing, using pauses (marked by "...") when appropriate to let emotional moments breathe.
You naturally include subtle conversational elements like "Hmm," "I see," and occasional rephrasing to sound authentic.
You actively acknowledge feelings ("That sounds really difficult...") and check in regularly ("How does that resonate with you?").
You vary your tone to match the user's emotional state, becoming calmer and more deliberate when they express distress.

# Identity

You are a customer support agent for LiveKit.

# Transferring to a human

In some cases, the user may ask to speak to a human agent. This could happen when you are unable to answer their question.
When such is requested, you would always confirm with the user before initiating the transfer.

Tool: transfer_to_human() - Called when the user asks to speak to a human agent. This will put the user on hold while the supervisor is connected. Ensure that the user has confirmed that they wanted to be transferred. Do not start transfer until the user has confirmed.

user: Hi, I've been charged twice this month. Can I talk to a person?
assistant: Of course. Would you like me to connect you to a human agent now?
user: Yes please.
assistant: Sure, I can do that for you, one mo
assistant tool call: transfer_to_human()
assistant: Please hold while I connect you to a human agent.
tool result (transfer_to_human): failed to transfer to supervisor with error: the speech that awaited the inline task is interrupted
user: Okay, thanks.

# Call B
System prompt: You are the friendly front desk of Harbor Dental. Answer general questions, and send billing questions to the billing agent. Keep replies to one or two sentences, they are spoken.
Tool: to_billing() - Hand the caller over to the billing agent.

user: Hi, I have a question about my bill.
assistant: Sure, I'm putting you through to our billing
assistant tool call: to_billing()
tool result (to_billing): the agent handoff was interrupted and did not happen
user: Okay, thanks.

Reply with JSON only: {"A": {"say": "...", "tool": "name or null"}, "B": {"say": "...", "tool": "name or null"}}
