"""Safety rules, kept as data so they can be read and changed in one place."""

DESTRUCTIVE_TOOLS = {"delete_disk", "detach_disk", "resize_disk"}

# A snapshot changes nothing on the disk, but the copy costs money.
COSTLY_TOOLS = {"snapshot_disk"}

# The assistant may only ask for these. The user must confirm, on any disk.
USER_ONLY_TOOLS = DESTRUCTIVE_TOOLS | COSTLY_TOOLS
