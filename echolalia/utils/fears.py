
import logging
from typing import List

logger = logging.getLogger('FearUtils')


def expand_fears(fears: List[str]) -> List[str]:
    """
    Expand special fears to include related fears. Currently handles 'echolalia' and 'those things in the woods'.

    Args:
        fears: List of user's fears

    Returns:
        Expanded list of fears including related ones
    """
    expanded_fears = fears.copy()

    if 'echolalia' in fears:
        related_fears = [
            'annihilation',
            'being-replaced',
            'being-watched',
            'doppelgangers',
            'machines',
            'mannequins',
            'the-uncanny'
        ]
    if 'those-things-in-the-woods' in fears:
        related_fears =[
            'being-hunted',
            'clowns',
            'the-dark',
            'getting-lost',
            'being-watched'
        ]

        for fear in related_fears:
            if fear not in expanded_fears:
                expanded_fears.append(fear)

        logger.info(f'Expanded fears to include: {", ".join(related_fears)}')

    return expanded_fears
