"""Storage analysis screens in the Files navigation stack."""
from functools import partial
from html import escape
import shutil

from . import analyzer as core
from .launcher import icon

VIEWS = {"analyzer", "usage", "largest", "cleaner", "clean-review", "clean-result", "clean-erase"}
PAGE = 12


def size(n):
    from .files import size as format_size
    return format_size(n)


def chart(report):
    arcs, legend = [], []
    offset = 0
    for kind, value in report.kinds.most_common():
        color = core.KINDS[kind]
        portion = 100 * value / max(1, report.total)
        if portion:
            arcs.append(f'<circle cx="50" cy="50" r="39" pathLength="100" stroke="{color}" '
                        f'stroke-dasharray="{portion:.5f} 100" stroke-dashoffset="{-offset:.5f}"/>')
        offset += portion
        legend.append(f'<div><i style="background:{color}"></i><span>{kind}</span><b>{size(value)}</b></div>')
    return ('<div class="space-summary"><div class="space-total"><svg viewBox="0 0 100 100" aria-hidden="true">'
            '<g fill="none" stroke-width="15" transform="rotate(-90 50 50)"><circle cx="50" cy="50" r="39" stroke="#ddf9e7"/>'
            + "".join(arcs) + '</g></svg><div><small>File sizes</small><strong>' + size(report.total)
            + f'</strong><small>{report.count:,} files</small></div></div><div class="space-key">'
            + "".join(legend) + "</div></div>")


class StorageUI:
    def __init__(self, files):
        self.f = files
        self.p = files.p
        self.b = self.p.button

    @property
    def access(self):
        return self.f.access

    def shortcut(self):
        from .dashboard import storage
        free,_,level = storage()
        meter = ""
        if level is not None:
            used = min(100,max(0,round(100-level)))
            meter = (f'<svg class="capacity" viewBox="0 0 60 60" aria-label="{used}% used">'
                     '<circle cx="30" cy="30" r="24" fill="none" stroke="#effff2" stroke-width="9"/>'
                     f'<circle cx="30" cy="30" r="24" fill="none" stroke="#176449" stroke-width="9" pathLength="100" '
                     f'stroke-dasharray="{used} 100" transform="rotate(-90 30 30)"/>'
                     f'<text x="30" y="34" text-anchor="middle" fill="#164733" font-size="12" font-weight="700">{used}%</text></svg>')
        note = free+" free · Smart Cleaner" if level is not None else "Large files &amp; Smart Cleaner"
        return self.b("analyzer", meter+'<span>Storage analyzer<small>'+note+'</small></span>'
                      + icon("out"), partial(self.f.go, "analyzer"), "file-row space-link")

    def dashboard(self):
        self.f.utility("resource","analyzer")

    def page(self, view, data, offset):
        return getattr(self, view.replace("-", "_"))(data, offset)

    def analyzer(self, data, offset):
        a = self.access
        html = "<h1>Storage analyzer</h1>"
        try:
            disk = shutil.disk_usage(a.home)
            html += '<div class="space-summary"><small>Termux volume · available</small><strong>' + size(disk.free)
            html += '</strong><small>of ' + size(disk.total) + ' total</small></div>'
        except OSError:
            html += "<small>Volume size unavailable</small>"
        html += self.b("smart", icon("refresh") + "Smart Cleaner" + icon("out"),
                       partial(self.scan, a.home, clean=True), "primary")
        html += "<small>Find older caches and temp files in Termux Home. Choose what to recycle after scanning.</small>"
        html += '<h2 class="file-heading">Analyze a location</h2>'
        for i, (label, path) in enumerate(a.locations.items()):
            html += self.b(f"analyze-{i}", icon("folder") + "<span>" + label + "</span>" + icon("out"),
                           partial(self.scan, path), "file-row")
        html += "<p>Scans include hidden files and filtered categories. Only names and file metadata are read. For a smaller scan, open a folder and use its ⋮ menu.</p>"
        return html + self.bin_link()

    def bin_link(self):
        return self.b("bin", icon("refresh") + "Recycle bin", partial(self.f.go, "bin"), "secondary")

    def scan(self, base, clean=False, replace=False):
        def done(report):
            if clean:
                self.start(report)
            elif replace:
                self.f.state = ("usage", report, 0)
            else:
                self.f.go("usage", report)
        self.p.job("Finding cleanup suggestions…" if clean else "Analyzing file sizes…",
                   partial(core.scan, self.access, self.p.lib, base, clean_only=clean), done)

    def title(self, base):
        return escape(next((k for k, v in self.access.locations.items() if base == v), base.name))

    def note(self, r):
        html = ""
        if r.partial:
            html += '<p role="alert">Partial scan. Entry or time limit reached. Scan a smaller folder for more detail.</p>'
        if r.skipped or r.duplicates:
            html += f"<small>Skipped {r.skipped:,} links or unavailable entries · {r.duplicates:,} repeated hard links</small>"
        return html

    def usage(self, r, offset):
        b = self.b
        html = ('<div class="row"><h1>' + self.title(r.base) + "</h1>" + b("rescan", icon("refresh", "Scan again"),
                partial(self.scan, r.base, replace=True), "tool") + "</div>")
        html += self.note(r) + chart(r)
        if r.eligible:
            html += b("clean", icon("refresh") + f"Smart Cleaner · {r.eligible:,} to review",
                      partial(self.start, r), "primary")
        elif r.base.is_relative_to(self.access.home):
            html += "<small>No eligible cleanup suggestions in this scan.</small>"
        if r.largest:
            html += b("largest", icon("sort") + "Largest files", partial(self.f.go, "largest", r), "secondary")
        html += '<h2 class="file-heading">Space by folder</h2>'
        for i, (folder, n) in enumerate(r.folders.most_common(15)):
            if folder is None:
                html += '<div class="file-row">' + icon("book") + '<span>Files here</span><small>' + size(n) + '</small></div>'
            elif folder.name.casefold() == core.file_ops.BIN:
                html += self.bin_link()
            else:
                html += b(f"sub-{i}", icon("folder") + "<span>" + escape(folder.name) + "</span><small>"
                          + size(n) + "</small>" + icon("out"), partial(self.scan, folder), "file-row")
        return html + "<small>Up to 15 largest groups. File sizes can differ from allocated disk space. Tap a folder to scan it.</small>"

    def pager(self, count, offset):
        view, data, _ = self.f.state
        html = '<div class="row">'
        for label, pos in (("Previous", offset-PAGE), ("Next", offset+PAGE)):
            if 0 <= pos < count:
                html += self.b("space-" + label, label, partial(setattr, self.f, "state", (view, data, pos)))
        return html + f"<small>{min(offset+1,count)}–{min(offset+PAGE,count)} of {count}</small></div>"

    def largest(self, r, offset):
        html = "<h1>Largest files</h1><p>Up to 40 files by size. Tap to inspect in Files. Size alone never triggers cleanup.</p>"
        html += self.note(r)
        for i, (n, path, _) in enumerate(r.largest[offset:offset+PAGE]):
            label = escape(path.name) + "<small>" + escape(str(path.parent.relative_to(r.base))) + "</small>"
            html += self.b(f"large-{i}", "<span>" + label + "</span><b>" + size(n) + "</b>",
                           partial(self.f.select, path), "file-row")
        return html + self.pager(len(r.largest), offset)

    def start(self, report):
        self.days = core.AGES[0]
        self.selected = set()
        self.f.go("cleaner", report)

    def age(self, days):
        self.days = days
        self.selected.clear()
        self.f.state = ("cleaner", self.f.state[1], 0)

    def toggle(self, item):
        if item in self.selected:
            self.selected.remove(item)
        elif len(self.selected) < core.MAX_BATCH:
            self.selected.add(item)
        else:
            raise ValueError("Review the current batch first. Maximum 100 files.")

    def page_selection(self, page):
        if all(item in self.selected for item in page):
            self.selected.difference_update(page)
        elif len(self.selected.union(page)) <= core.MAX_BATCH:
            self.selected.update(page)
        else:
            raise ValueError("Review the current batch first. Maximum 100 files.")

    def cleaner(self, r, offset):
        rows = [x for x in r.suggestions if x.info.st_mtime <= r.scanned - self.days * core.DAY]
        page = rows[offset:offset+PAGE]
        b = self.b
        html = "<h1>Smart Cleaner</h1>" + self.note(r)
        html += '<div class="space-summary"><small>' + self.title(r.base) + ' · ' + str(len(rows)) + ' to review</small>'
        html += "<strong>" + size(sum(x.info.st_size for x in rows)) + "</strong><small>Suggested file sizes</small></div>"
        html += "<small>Last modified at least</small><div class='group'>"
        for days in core.AGES:
            html += b("age-" + str(days), f"{days} days", partial(self.age, days), "active" if self.days == days else "")
        html += "</div>"
        if r.eligible > len(r.suggestions):
            html += "<small>Showing matches among the 500 largest suggestions. Scan smaller folders for more.</small>"
        if self.selected:
            selected = tuple(x for x in rows if x in self.selected)
            html += b("review-clean", f"Review {len(selected)} · " + size(sum(x.info.st_size for x in selected)),
                      partial(self.f.go, "clean-review", selected), "primary")
        if page:
            label = "Clear page" if all(x in self.selected for x in page) else "Select page"
            html += '<div class="row">' + b("pick-page", label, partial(self.page_selection, page))
            html += b("clear-picks", "Clear all", self.selected.clear) + "</div>"
        else:
            html += "<p>No matching files. Recent files, project environments and general downloads are left alone.</p>"
        for i, item in enumerate(page):
            path = escape(str(item.path.relative_to(self.access.home)))
            age = int((r.scanned - item.info.st_mtime) / core.DAY)
            label = ('<b class="space-mark chosen" aria-label="Selected">✓</b>' if item in self.selected
                     else '<b class="space-mark" aria-label="Not selected"></b>')
            protected = " · Protected" if self.access.required(item.path) == 2 else ""
            html += b(f"pick-{i}", f'{label}<span>{path}<small>{item.reason} · {age} days{protected}</small></span>'
                      + "<small>" + size(item.info.st_size) + "</small>", partial(self.toggle, item), "file-row")
        if rows:
            html += self.pager(len(rows), offset)
        html += "<small>Changing the age clears your selection.</small>"
        html += ("<details><summary>What does Smart Cleaner check?</summary>"
                 "<p>Older .tmp and .temp files in tmp or temp folders, Python bytecode with source, "
                 "pytest indexes, npm debug logs and pip version checks. Only Termux Home is eligible. "
                 "Managed and linked projects, dependencies and shared storage are excluded.</p></details>")
        return html + self.bin_link()

    def access_button(self, paths):
        required = max(self.access.required(path) for path in paths)
        if self.access.level >= required and required <= 2:
            return ""
        label = "Protected writes required" if required == 2 else "Normal writes required"
        return self.b("unlock-clean", icon("shield") + label, partial(self.f.go, "access"), "secondary")

    def clean_review(self, items, offset):
        title = "Recycle this file?" if len(items) == 1 else f"Recycle {len(items)} files?"
        html = f"<h1>{title}</h1><p>Close tools using these files first. Moving files to the bin does not free storage. You can restore them later.</p>"
        html += "<pre>" + escape("\n".join(str(x.path) for x in items)) + "</pre>"
        gate = self.access_button([x.path for x in items])
        html += gate or self.b("recycle-clean", "Move to recycle bin", partial(self.run, items), "primary")
        return html + self.b("cancel", "Cancel", self.f.back, "secondary")

    def run(self, items):
        def done(result):
            moved, skipped = result
            self.selected.clear()
            self.f.reset()
            self.f.recent.clear()
            self.f.clip = None
            self.f.go("analyzer")
            self.f.go("clean-result", (moved, f"Recycled {len(moved)} · Skipped {skipped}"))
        self.p.job("Rechecking and recycling…", partial(core.recycle, self.access, self.p.lib, items, self.days), done)

    def clean_result(self, data, offset):
        moved, message = data
        html = "<h1>Cleanup results</h1><p role='status'>" + escape(message) + "</p>"
        if moved:
            html += '<div class="space-summary"><small>In the recycle bin</small><strong>' + size(sum(info.st_size for _, info in moved)) + "</strong><small>Space is still in use</small></div>"
            gate = self.access_button([record[1] for record, _ in moved])
            html += gate or (self.b("undo-clean", "Restore batch", partial(self.finish, moved, False), "primary")
                             + self.b("review-erase", "Free space permanently…", partial(self.f.go, "clean-erase", moved), "secondary"))
        return html + self.bin_link() + self.b("again", "Back to analyzer", self.f.back, "secondary")

    def clean_erase(self, moved, offset):
        title = "Delete this file forever?" if len(moved) == 1 else f"Delete {len(moved)} files forever?"
        html = f"<h1>{title}</h1><p>This affects only the listed files from this cleanup. You cannot undo it.</p>"
        html += "<pre>" + escape("\n".join(str(row[0][1]) for row in moved)) + "</pre>"
        html += self.b("cancel", "Keep in bin", self.f.back, "primary")
        return html + self.b("erase-clean", "Delete forever", partial(self.finish, moved, True), "secondary space-danger")

    def finish(self, moved, erase):
        def done(remaining):
            if erase:
                self.f.back()
            label = "Permanently deleted" if erase else "Restored"
            note = f"{label} {len(moved)-len(remaining)} of {len(moved)}."
            if remaining:
                note += " Check changed files, permissions or name conflicts in the bin."
            self.f.state = ("clean-result", (remaining, note), 0)
        self.p.job("Updating recycle bin…", partial(core.finish, self.access, moved, erase), done)
