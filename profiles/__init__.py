"""Built-in profiles for the minimal-agent framework.

Import any profile directly::

    from profiles.default import default_profile
    from profiles.research import research_profile
    from profiles.support import support_profile
    from profiles.coding import coding_profile
"""

from profiles.default import default_profile
from profiles.research import research_profile
from profiles.support import support_profile
from profiles.coding import coding_profile

__all__ = [
    "default_profile",
    "research_profile",
    "support_profile",
    "coding_profile",
]
