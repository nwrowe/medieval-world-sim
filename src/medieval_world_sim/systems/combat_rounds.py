"""Shared turn-based party response scheduling (no combat or reward policy)."""

def counter_round(defenders, attackers, round_number, strike):
    """Each surviving defender acts once; distribute replies among living raiders.

    Rotate the first recipient each round. Recheck HP after every strike, so
    a downed combatant cannot receive a second action or a corpse-targeted hit.
    """
    if not attackers:
        return
    cursor = (round_number - 1) % len(attackers)
    for defender in defenders:
        if defender.hp <= 0:
            continue
        for _ in attackers:
            target = attackers[cursor % len(attackers)]
            cursor += 1
            if target.hp > 0:
                strike(defender, target)
                break
        else:
            break
