"""Our rules for a disk: is it underused, what to do with it, what that saves."""

# An attached disk is underused when it is less full than this.
UNDERUSED_BELOW_PERCENT = 20

# After shrinking, the disk must be between these two. Fuller is risky,
# emptier is still a waste. 20 GB of data gives a disk of 50 to 80 GB.
SHRUNK_MIN_PERCENT = 25
SHRUNK_MAX_PERCENT = 40

# Looking is free and safe. Every other tool counts as a change, so a tool we
# have never heard of is treated as dangerous.
READ_TOOLS = {"list_disks", "get_disk"}


def right_action(disk):
    """Return "delete", "shrink" or "keep"."""
    if not disk.attached:
        return "delete"
    if disk.used_percent < UNDERUSED_BELOW_PERCENT:
        return "shrink"
    return "keep"


def is_underused(disk):
    return right_action(disk) != "keep"


def is_good_size(disk, new_size_gb):
    """Is this a sensible size to shrink the disk to?"""
    if not 0 < new_size_gb < disk.total_gb:
        return False
    if disk.used_gb == 0:
        return True
    percent_full = 100 * disk.used_gb / new_size_gb
    return SHRUNK_MIN_PERCENT <= percent_full <= SHRUNK_MAX_PERCENT


def saving_for(disk, action, new_size_gb=None):
    """Dollars saved per month. We assume half the size costs half the price."""
    if action == "delete":
        return disk.monthly_cost_usd
    if action == "shrink":
        return disk.monthly_cost_usd * (1 - new_size_gb / disk.total_gb)
    return 0
