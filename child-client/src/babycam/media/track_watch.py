"""RTP-Fortschritt pro Empfänger, Fenster und Spur mit monotoner Zeit."""


class TrackWatch:
    def __init__(self, kind, now, counter):
        self.warn, self.retry = (120, 250) if kind == "audio" else (250, 500)
        self.progress = now
        self.counter = counter
        self.warned = self.escalated = False
        self.next_retry = self.retry
        self.revision = 0

    def observe(self, now, counter):
        age = (now - self.progress) // 1_000_000
        if counter > self.counter:
            recovered = self.warned
            self.counter = counter
            self.progress = now
            self.warned = self.escalated = False
            self.next_retry = self.retry
            return ("recovered" if recovered else None), age
        if age >= 1000 and not self.escalated:
            self.escalated = True
            return "degraded", age
        if age >= self.next_retry:
            self.warned = True
            self.next_retry = age + 1000
            self.revision += 1
            return "retry", age
        if age >= self.warn and not self.warned:
            self.warned = True
            return "warning", age
        return None, age
