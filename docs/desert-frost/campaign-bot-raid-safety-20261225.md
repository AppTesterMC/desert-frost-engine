# Campaign bot: raid and prisoner safeguards

The campaign bot rechecks a gathering site before Paul departs. During that
specific worm journey it also checks the destination after each game period.
If the site becomes hostile or a battle begins, the bot redirects to the
departure point when it is safe, or to the nearest known safe place. The
redirect receives a new route-step allowance, so a longer detour does not
silently skip its remaining travel time. Ordinary player travel and the bot's
deliberate journeys into battle do not enable this behavior.

If no known safe landing exists, the bot logs that fact and the game continues
under its normal rules. Paul may still die; the safeguard does not guarantee
survival in that situation.

On DOS floppy, an independent attack counts Fremen already at the target,
including prisoners, before selecting new arrivals. If the remaining slots
cannot supply the bot's required force, the independent attack is withheld
and the player-led gathering plan remains available. The game's original
ninth-arrival rule is unchanged. The corresponding CD independent-attack
strategy is not yet fixed: applying the floppy limit to CD caused other
campaign seeds to fail, so CD retains its previous selection behavior.

`scripts/check_speedrun_orders.sh` includes constructed floppy controls for
one prisoner: an attack requiring eight new arrivals is withheld, while seven
attackers receive real move orders, arrive, and leave the prisoner linked at
the fort. `scripts/check_campaign_bot_regressions.sh` runs constructed CD
controls for an in-flight raid, no available refuge, and a distant refuge,
then checks the formerly failing floppy seed 5 and CD seed 12 campaigns.

The constructed controls modify game state for testing. The campaign checks
use the declared assisted setup and may reload saves; they do not prove a
natural original-game playthrough, complete player-input coverage, or full
fidelity for the conditions in `CONDIT.HSQ`.
