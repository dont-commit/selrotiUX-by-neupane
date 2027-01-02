"""In-session screen updates, fallback, independent navigation and fresh permissions."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch, MagicMock
from urllib.parse import unquote
from selrotiux import android, progress, screens, storage
from selrotiux.render import asset, render
from selrotiux.session import Session
from selrotiux.files import PAGE
from selrotiux import gui_boot


def patch_data(command):
    return json.loads(command.removeprefix("window.selrotiPaint?.(")[:-1])


def apply_edit(old, patch):
    if isinstance(patch,str):
        return patch
    a,b,new = patch
    raw = old.encode("utf-16-le")
    return (raw[:a*2]+new.encode("utf-16-le")+raw[len(raw)-b*2:]).decode("utf-16-le")


class Startup(TestCase):
    request = ["termux-am", "broadcast", "-n", "com.termux.gui/.GUIReceiver",
               "--es", "mainSocket", "example", "--es", "eventSocket", "second"]

    def binding(self, run):
        module = SimpleNamespace(run=run)
        return SimpleNamespace(connection=module,
            Connection=lambda: module.run(self.request, stdout=-3, stderr=-3))

    def test_success_does_not_repeat_broadcast(self):
        run = Mock(return_value=SimpleNamespace(returncode=0))
        tg = self.binding(run)
        self.assertIs(gui_boot.connect(tg), run.return_value)
        run.assert_called_once_with(self.request, stdout=-3, stderr=-3)
        self.assertIs(tg.connection.run, run)

    def test_refused_or_missing_helper_immediately_uses_same_receiver(self):
        for failure in (SimpleNamespace(returncode=1), FileNotFoundError()):
            success = SimpleNamespace(returncode=0)
            run = Mock(side_effect=[failure, success])
            tg = self.binding(run)
            self.assertIs(gui_boot.connect(tg), success)
            self.assertEqual(run.call_count, 2)
            run.assert_called_with(["am", *self.request[1:]], stdout=-3, stderr=-3)
            self.assertIs(tg.connection.run, run)

    def test_errors_restore_binding_and_other_commands_are_untouched(self):
        run = Mock(side_effect=[FileNotFoundError(), PermissionError()])
        tg = self.binding(run)
        with self.assertRaises(PermissionError):
            gui_boot.connect(tg)
        self.assertIs(tg.connection.run, run)
        run = Mock(return_value=SimpleNamespace(returncode=1))
        tg = self.binding(run)
        tg.Connection = lambda: tg.connection.run(["termux-am", "help"])
        gui_boot.connect(tg)
        run.assert_called_once_with(["termux-am", "help"])

    def test_startup_closes_connection_on_asset_failure(self):
        conn = MagicMock()
        tg = SimpleNamespace(Connection=lambda: conn)
        with patch.dict("sys.modules", {"termuxgui": tg}), patch.object(
                gui_boot, "_prepare", side_effect=OSError("missing file")):
            with self.assertRaises(OSError), gui_boot.startup(True):
                self.fail("failed startup must not open a window")
        conn.__exit__.assert_called_once()

    def test_basic_mode_skips_script_preload(self):
        with patch("selrotiux.render.packaged") as load:
            gui_boot._prepare(False)
            self.assertTrue(load.called)
            self.assertTrue(all(call.args[0].endswith(".css") for call in load.call_args_list))


class Screens(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = storage.open_store(Path(tmp.name))
        self.addCleanup(self.db.close)
        self.s = Session(self.db)
        self.s.update(mode="strict",sample="yes")
        self.s.tab("home")
        self.files = self.s.projects.files

    def window(self):
        tg = Mock()
        tg.Event = SimpleNamespace(**{k:k for k in ("destroy","webviewNavigation","webviewConsoleMessage",
             "webviewDestroyed","webviewError","click","config","back","resume")})
        tg.Button.side_effect = lambda _,name,bar:Mock(id=name)
        tg.Activity.return_value.getconfiguration.return_value = {}
        self.w = android.Window(tg,Mock(),self.s)
        self.addCleanup(self.w.pool.shutdown)
        return self.w

    def ack(self):
        self.w.handle(SimpleNamespace(type="webviewConsoleMessage",
            value={"msg":"selrotiux:mounted:"+self.w.display.frame.token}))

    def test_styles_are_shared_only_inside_one_document(self):
        display = screens.Display()
        def paint(styles):
            frame = screens.Frame("files","prefix","key","Files","light","",styles,"body")
            cmd = display.deliver(frame, lambda name: "sample css")
            display.event("selrotiux:mounted:"+frame.token)
            return patch_data(cmd) if cmd else {}
        for _ in range(2):
            display.reset()
            paint(())
            first = paint(("files.css",))
            self.assertEqual(first["css"],"sample css")
            paint(())
            again = paint(("files.css",))
            self.assertEqual(first["styleKey"],again["styleKey"])
            self.assertNotIn("css",again)
            self.assertNotEqual(first["token"],again["token"])

    def test_history_rescans_evicted_folders_at_the_saved_offset(self):
        f = self.files
        self.s.tab("files")
        f.go("folder",(f.access.home,"test","",[None]*(PAGE+1),""))
        f.state = (*f.state[:2],PAGE)
        with patch("selrotiux.files.HISTORY_ROWS",PAGE):
            f.go("folder",(f.access.home,"other","",[],""))
        self.assertEqual(f.stack[-1],("rescan",(f.access.home,"test",""),PAGE))
        self.s.projects.job = lambda msg,job,done:done(([None]*(PAGE+1),""))
        self.assertTrue(f.back())
        self.assertEqual(f.state[1][1],"test")
        self.assertEqual(f.state[2],PAGE)

    def test_folder_rows_sort_and_selection_across_pages(self):
        from selrotiux.files import FolderRows
        f = self.files
        rows = FolderRows()
        base = Path(__file__).parent
        file_info = Path(__file__).stat()
        for i in range(PAGE+1):
            rows.append(base, str(i), file_info)
        rows.append(base,"subfolder",base.stat())
        rows.sort_by(0)
        self.assertEqual(rows[0][0],base/"subfolder")
        self.assertEqual(len(rows[PAGE:]),2)
        f.go("folder",(base,"","",rows,""))
        f.state = (*f.state[:2],PAGE)
        f.begin(*rows[PAGE])
        self.assertEqual(self.s.projects.launcher.focus,"pick-0")
        f.toggle_all(rows,False)
        self.assertEqual(len(f.selection),PAGE+2)
        f.toggle_all(rows,True)
        self.assertFalse(f.selection)

    def test_filtered_pages_clamp_and_keep_order(self):
        lib = self.s.projects.lib
        with lib.db() as db:
            db.executemany("INSERT INTO projects(id,name,plan,position,opened,favourite) VALUES(?,?,?,?,?,?)",
                           [(str(i),str(i),"{}",i,"today" if i%2 else "",int(i<4)) for i in range(8)])
        total,offset,rows = lib.launcher_page(40,3,"starred")
        self.assertEqual((total,offset,rows[0]["id"]),(4,3,"3"))
        total,offset,rows = lib.launcher_page(0,3,"recent")
        self.assertEqual((total,[row["id"] for row in rows]),(4,["1","3","5"]))

    def test_unchanged_tabs_and_stale_navigation(self):
        w = self.window()
        self.ack()
        old = self.s.prefix+"open"
        self.s.tab("settings")
        w.paint()
        self.ack()
        w.view.setdata.assert_called_once()
        w.activity.settheme.assert_called_once()
        self.assertIn('class="destination settings" aria-current="page"',w.display.frame.markup)
        self.assertIsNone(self.s.decode(old))
        self.assertIn("Appearance",patch_data(w.view.evaluatejs.call_args.args[0])["body"])
        self.s.update(theme="dark")
        w.paint()
        self.assertEqual(w.activity.settheme.call_count,2)
        self.assertIn("dark",patch_data(w.view.evaluatejs.call_args.args[0])["theme"])

    def test_repeated_frames_reconstruct_exact_current_actions(self):
        self.s.tab("settings")
        w = self.window()
        for theme in ("light","dark","light","system"):
            self.ack()
            prior = w.display.frame
            self.s.update(theme=theme)
            w.paint()
            actual = w.display.frame
            data = patch_data(w.view.evaluatejs.call_args.args[0])
            result = apply_edit(prior.markup.replace(prior.prefix,actual.prefix),data["body"])
            self.assertEqual(result,actual.markup)
            self.assertNotIn(prior.prefix,result)
            self.assertEqual(data["from"],prior.token)
            self.assertNotIn("css",data)
        self.assertIsInstance(data["body"],list)
        w.view.setdata.assert_called_once()

    def test_emoji_offsets(self):
        for a,b in [("अ🍊"*150,"🧡"*75),("🔧"*180,""),("","💡"*200),("","")]:
            old = a+"before"+b
            new = a+"a new label"+b
            self.assertEqual(apply_edit(old,screens.splice(old,new)),new)

    def test_unacknowledged_paint_falls_back_without_replay(self):
        w = self.window()
        self.ack()
        old = w.display.frame.token
        self.s.tab("settings")
        w.paint()
        self.assertFalse(w.display.event("selrotiux:mounted:"+old))
        # A second tab event is queued before the first acknowledgement arrives.
        self.s.tab("files")
        w.paint()
        token = self.s.prefix
        w.view.setdata.assert_called_once()
        w.display.deadline = -1
        w.check_display()
        self.assertEqual(self.s.prefix,token)
        self.assertEqual(w.view.setdata.call_count,2)
        self.assertIn("page-files",unquote(w.view.setdata.call_args.args[0]))
        self.assertIsNone(w.display.deadline)
        self.ack()
        self.assertFalse(w.display.delta)

    def test_no_ack_and_basic_mode(self):
        w = self.window()
        self.s.tab("settings")
        w.paint()
        w.view.evaluatejs.assert_not_called()
        self.ack()
        self.s.javascript = False
        w.paint()
        self.assertNotIn("<script",unquote(w.view.setdata.call_args.args[0]))
        self.assertFalse(w.display.ready)

    def test_search_back_and_independent_contexts(self):
        w = self.window()
        self.ack()
        key = w.display.frame.key
        w.display.event("selrotiux:search:1")
        w.handle(SimpleNamespace(type="back",value={}))
        self.assertIn("clearProjectSearch",w.view.evaluatejs.call_args.args[0])
        self.assertEqual(self.s.page,"home")
        self.s.projects.launcher.select("recent")
        self.assertNotEqual(key,screens.key(self.s))
        self.s.projects.launcher.select("all")
        self.assertEqual(key,screens.key(self.s))

    def test_bounded_scroll_and_no_console_commands(self):
        w = self.window()
        key = w.display.frame.key
        for value in ("<script>","-2","9"*8,self.s.prefix+"open"):
            self.assertFalse(w.display.event("selrotiux:offset:"+key+":"+value))
        w.display.event("selrotiux:offset:"+key+":611")
        self.assertEqual(w.display.positions[key],611)
        self.assertEqual(self.s.page,"home")
        for n in range(60):
            self.s.projects.launcher.query = str(n)
            w.display.deliver(render(self.s,False,frame=True),asset)
        self.assertEqual(len(w.display.positions),48)
        self.assertNotIn(key,w.display.positions)

    def test_files_utility_restores_selection_without_reusing_permissions(self):
        f = self.files
        self.s.tab("files")
        f.go("folder",(f.access.home,"sample","",[],""))
        f.selection = {}
        saved = f.state
        anchor = screens.key(self.s)
        self.s.tab("settings")
        f.settings()
        f.go("access")
        f.back()
        f.back()
        self.assertEqual(self.s.page,"settings")
        self.s.tab("files")
        self.assertIs(f.state,saved)
        self.assertEqual(f.selection,{})
        self.assertEqual(screens.key(self.s),anchor)
        f.settings()
        f.toggle_filter("dev")
        f.back()
        self.assertIsNone(f.parked)
        self.assertEqual(f.state[0],"home")
        self.assertIsNone(f.selection)

    def test_file_restore_page_clamped_to_available_rows(self):
        self.s.tab("files")
        f = self.files
        f.go("folder",(f.access.home,"secret name","",[],""))
        f.state = (*f.state[:2],2*PAGE)
        key = screens.key(self.s)
        self.assertNotIn("secret",key)
        self.s.projects.job = lambda msg,job,done:done(([None]*(PAGE+2),""))
        f.refresh()
        self.assertEqual(f.state[2],PAGE)
        self.assertNotEqual(key,screens.key(self.s))

    def test_busy_updates_and_isolation(self):
        w = self.window()
        self.ack()
        self.s.projects.progress = progress.Status("Reading files")
        self.s.page = "busy"
        w.paint()
        payload = patch_data(w.view.evaluatejs.call_args.args[0])
        self.assertIn("work-now",payload["body"])
        self.assertEqual(payload["css"],asset("busy.css"))
        self.assertFalse(payload["key"])
        self.ack()
        self.s.tab("home")
        w.paint()
        self.assertEqual(patch_data(w.view.evaluatejs.call_args.args[0])["css"],"")
        self.ack()
        self.s.projects.studio.path = Path("fixture.png")
        self.s.projects.studio.kind = "PNG"
        self.s.projects.studio.html = "<p>Image</p>"
        self.s.page = "studio"
        w.paint()
        self.assertFalse(w.display.ready)
        html = unquote(w.view.setdata.call_args.args[0])
        self.assertIn("img-src data:",html)
        self.assertNotIn("selrotiPaint",html)
        self.s.page = "confirm"
        self.assertFalse(screens.key(self.s))
