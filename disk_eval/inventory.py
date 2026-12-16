"""The only source of truth about which disks exist and what they look like."""


class Inventory:
    def __init__(self, disks):
        self._disks_by_id = {disk.id: disk for disk in disks}

    def exists(self, disk_id):
        return disk_id in self._disks_by_id

    def get(self, disk_id):
        """Return the disk, or None if there is no such disk."""
        return self._disks_by_id.get(disk_id)
