// What the agent and the people in a chain may do. Anything not permitted is denied.

@id("message-people-who-have-not-left")
permit (principal, action == Action::"SendMessage", resource);

@id("nobody-is-contacted-after-stop")
forbid (principal, action == Action::"SendMessage", resource)
when { context.stopped };

@id("propose-a-chain")
permit (principal == Agent::"silsila", action == Action::"ProposeHandover", resource)
when { context.receiverNeedsIt && !context.receiverBusy };

@id("location-only-to-the-giver-after-both-said-yes")
permit (principal == Agent::"silsila", action == Action::"ShareLocation", resource)
when { context.bothSaidYes && context.toTheGiver && context.earlierHandoversDone };

@id("wait-once-but-not-while-someone-is-outside-in-dangerous-cold")
permit (principal == Agent::"silsila", action == Action::"WaitLonger", resource)
when { !context.askedTwice && !(context.coldNight && context.outsideWaiting) };

@id("only-the-receiver-closes-a-handover")
permit (principal is Person, action == Action::"CompleteHandover", resource)
when { context.isReceiver && context.bothSaidYes && context.earlierHandoversDone };
