"""What CatClaw says in Slack while it works: shuffled decks of short lines, chosen in code (no model call, so it is instant even when the gateway is asleep).

Each group matches one REAL state, so no line says something untrue: AWAKE, ASLEEP (waking takes up to a minute), WAITING (with the true place in line),
STILL WORKING, RETRYING, COULD NOT ANSWER, INTERRUPTED. A group is a deck of cards: every line is used once, in random order, before any repeats.
Nothing here ever contains an error code; codes go to the audit log only."""
import random

AWAKE = (
    "Ears up. Let me look.",
    "On it. Following the cable.",
    "Good question. Sniffing around the switch.",
    "One moment, I'm asking the box I live in.",
    "Paws on the console. Back shortly.",
    "Let me check before I purr about it.",
    "Looking at live data, not guessing.",
    "I heard you. Checking my evidence.",
    "Give me a moment, I read slowly and carefully.",
    "Down the patch panel I go.",
    "Whiskers twitching. Reading the switch now.",
    "Let me take a proper look at that.",
    "Tail up, eyes open. Checking now.",
    "I'll go and see what the switch says.",
    "Hang on, I'm looking at the real thing.",
    "Checking the facts first, then I'll answer.",
    "Let me read what the switch is doing right now.",
    "Good one. Pouncing on the data.",
)
ASLEEP = (
    "You caught me napping. Waking up, this can take a minute.",
    "Stretching first. I was asleep to save memory.",
    "Yawn. One minute, small box, big stretch.",
    "I sleep when it's quiet. Waking up for you now.",
    "Curled up in a sunny spot on the switch. Give me a minute to wake up.",
    "Rubbing my eyes. Back with you in about a minute.",
    "I dozed off to save power. Waking up now, up to a minute.",
    "Hold on, I'm getting up. Waking takes a little while.",
    "Zzz... oh, hello. Waking up for you, this can take a minute.",
    "The switch is quiet, so I was resting. Warming up now.",
    "One big stretch and a yawn, then I'll look into it.",
    "Waking up from my nap. Please give me up to a minute.",
)
WAITING = (
    "I'm helping somebody else first. You're number {n}.",
    "One question at a time in this small box. You're number {n} in line.",
    "Somebody is ahead of you, and I'll get to you next. You're number {n}.",
    "I'm busy with another question. You're number {n} in line.",
    "Small box, one thing at a time. You're number {n}.",
    "Please wait your turn with me: you're number {n} in line.",
    "I've noted your question. You're number {n}, and I'll be right with you.",
    "Another question is first. You're number {n}.",
)
WAITING_SAME_THREAD = (
    "I'm still working on your previous question in this thread. This one is number {n}.",
    "Your earlier question in this thread is still being answered. This one is number {n}.",
)
STILL = (
    "Still on it. This one takes some digging.",
    "Still here, still looking.",
    "Not forgotten. I'm waiting for one of my specialists.",
    "This one needs a bit longer. I haven't given up.",
    "Still working. Some checks are slow on a small box.",
    "Thanks for waiting. I'm still reading.",
    "Almost there, I hope. Still working on it.",
    "Still digging. I'll answer as soon as I have it.",
)
RETRYING = (
    "Waking up was slow. I'm trying once more.",
    "That didn't work the first time. Trying one more time now.",
    "I couldn't wake up properly. Giving it one more try.",
    "Stumbled on the way up. Trying again, once.",
)
COULD_NOT = (
    "I couldn't get my thoughts together this time. Please ask me again in a minute.",
    "That one got away from me. Please try once more.",
    "I wasn't able to answer that one. Please ask me again in a minute.",
    "Sorry, I lost the thread. Please ask again shortly.",
    "I didn't manage to finish that. Asking again in a minute should work.",
    "That didn't work out this time. Please try again in a little while.",
    "I'm sorry, I couldn't answer that. Nothing was changed. Please try again soon.",
    "I tripped over my own paws on that one. Please ask again in a minute.",
)
COULD_NOT_AFTER_RETRY = (
    "I tried twice and still couldn't answer. Please ask me again in a few minutes.",
    "I woke up slowly and tried again, but it still didn't work. Please try again in a few minutes.",
)
INTERRUPTED = (
    "I was restarted while I was working on your question, so it was lost. Please ask it again.",
    "I was restarted before I could answer. Please ask me again.",
)

GROUPS = {"awake": AWAKE, "asleep": ASLEEP, "waiting": WAITING, "waiting_same_thread": WAITING_SAME_THREAD, "still": STILL,
          "retrying": RETRYING, "could_not": COULD_NOT, "could_not_after_retry": COULD_NOT_AFTER_RETRY, "interrupted": INTERRUPTED}


class Lines:
    """pick(group, n=None) -> one line. A shuffled deck per group; a new shuffle never starts with the card just played."""

    def __init__(self, rng=None):
        self.rng = rng or random.Random()
        self.decks = {}
        self.last = {}

    def pick(self, group, n=None):
        deck = self.decks.get(group)
        if not deck:
            deck = list(GROUPS[group])
            self.rng.shuffle(deck)
            if len(deck) > 1 and deck[-1] == self.last.get(group):   # the next card drawn (end of list) must not repeat the card just played
                deck[0], deck[-1] = deck[-1], deck[0]
            self.decks[group] = deck
        line = deck.pop()
        self.last[group] = line
        return line.format(n=n) if "{n}" in line else line
