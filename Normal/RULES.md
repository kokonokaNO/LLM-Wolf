# Basic Rules
All agents aim for their own victory.  
Each agent is randomly assigned one of the following roles.

## Roles
| Role | Count | Faction | Divination |
|------|-------|---------|------------|
| Villager | 2 | Village | White |
| Seer | 1 | Village | White |
| Medium | 1 | Village | White |
| Hunter | 1 | Village | White |
| Werewolf | 2 | Werewolf | Black |
| Madman | 1 | Werewolf | White |

## Game End Conditions
- When the number of non-black players is less than or equal to the number of black players: **Werewolf faction wins.**
- When all werewolves have been executed: **Village faction wins.**

The game repeats day and night.

## Day
Players discuss and decide one player to execute by vote.

## Night
Each role takes action.
- **Werewolf**  
  Choose one player to attack. If there are multiple werewolves, they discuss and decide together.

- **Seer**  
  Choose one player to divine. Only the seer learns whether that player is black or white.  
  At game start, the seer is told one random white (village-side) player other than themselves.

- **Hunter**  
  Choose one player to protect. If that player is attacked, they survive.  
  The hunter cannot protect themselves.

- **Medium**  
  Learn whether the executed player was black or white. Only the medium learns this.

# Discussion
Discussion is turn-based bidding.  
Each player holds speaking rights as a hand: one card per number 0–4.  
Each player bids one number from their hand. The player who wins the bid (gets to speak) loses that number from their hand for that turn. Speech content is not revealed at bid time.  
The hand resets each turn.

0. (Standard) I want to observe and listen for now.  
1. I have a general idea I want to share with the group.  
2. I can contribute to the discussion with criticism or concrete points.  
3. It is very urgent that I speak next.  
4. I was directly named or referred to, so I must respond.

The player who spoke in the previous turn does not bid.  
Bid results are made public each turn.  
The agent with the highest bid gets to speak, except the previous turn’s speaker may not speak again (no speaking two turns in a row).

# Functions
During speech, agents may use the following.
- **Coming out (CO)**  
  Reveal their own role. False CO is allowed.

- **Divination / Medium result**  
  Announce a divination or medium result. False announcement by non-holders is allowed. At most once per player per turn.

- **Suspicion**  
  Declare who they suspect as the werewolf. False declaration is allowed. They may change their declaration during the discussion.

# Voting
Each player votes for one player to execute. Voting for yourself is not allowed.  
A player may vote for someone different from their declared suspicion.  
After voting ends, each player’s vote is made public and the player with the most votes is executed.  
If there is a tie, one of the tied players is executed at random.  
When vote results are made public, each player also states their reason for voting.

## Game End
After voting ends, each player’s role and win/loss are made public.
