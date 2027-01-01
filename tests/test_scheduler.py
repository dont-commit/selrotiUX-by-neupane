"""Calendar, review, cancellation, ownership and single-delivery checks."""
from contextlib import nullcontext
from dataclasses import replace
from datetime import datetime
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from selrotiux import scheduler as jobs, storage
from selrotiux.automation import Plan, Store
from selrotiux.file_access import Access
from selrotiux.render import render
from selrotiux.session import Session


def at(value):
    return int(datetime.fromisoformat(value).timestamp())


class Calendar(unittest.TestCase):
    def test_recurrence(self):
        friday = at("2027-01-01 09:05")
        rule = jobs.Rule("weekdays",clock="09:00")
        self.assertEqual(rule.next(friday),at("2027-01-04 09:00"))
        self.assertEqual(replace(rule,mode="daily").next(friday),at("2027-01-02 09:00"))
        self.assertEqual(replace(rule,mode="weekly",date="2026-12-25").next(friday),at("2027-01-08 09:00"))
        self.assertEqual(jobs.Rule(minutes=15).next(2710,0),3600)
        self.assertEqual(jobs.Rule(minutes=15).next(0),900)

    def test_once_and_bad_dates(self):
        rule = jobs.Rule("once",date="2027-01-05")
        self.assertIsNone(rule.next(100,10))
        for invalid in (rule,replace(rule,mode="other"),replace(rule,clock="32:61"),replace(rule,minutes=1)):
            with self.assertRaises(ValueError):
                invalid.next(at("2027-02-01 00:01"))

    def test_foreign_jobs(self):
        job = jobs.AndroidJob(Path("/test"),Path("/home"))
        job.call = Mock(return_value=f"Pending Job {job.job}: /other/script    (persisted)")
        with self.assertRaises(ValueError):
            job.sync(False)
        job.call.assert_called_once_with("--pending")
        job.call = Mock(return_value="bad result")
        with self.assertRaises(ValueError):
            job.sync(True)
        job.call = Mock(return_value="Pending Job 1: /other/script    (persisted)")
        job.sync(False)
        job.call.assert_called_once_with("--pending")

    def test_scoped_cancel(self):
        job = jobs.AndroidJob(Path("/test"),Path("/home"))
        job.call = Mock(side_effect=[f"Pending Job {job.job}: {job.path}    (periodic: 900000ms) (persisted)","OK","No jobs found"])
        job.sync(False)
        job.call.assert_any_call("--cancel","--job-id",job.job)

    def test_noninteractive(self):
        plan = Plan("test","test",str(Path.cwd()))
        args = [[sys.executable,"-I","-c","import sys; sys.exit(8)"],["missing-command"]]
        self.assertEqual(jobs.execute(plan,args,lambda: True),"Run 1 · step 1 · exit 8")
        self.assertEqual(jobs.execute(plan,args,lambda: False),"Cancelled")
        with patch.object(jobs,"LIMIT",0):
            self.assertEqual(jobs.execute(plan,args,lambda: True),"Timed out")


class Scheduling(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        db = storage.open_store(self.root)
        self.addCleanup(db.close)
        self.s = Session(db)
        self.s.update(mode="strict")
        p = self.s.projects
        p.job = lambda msg,task,done:done(task())
        self.ui = p.automation.schedules
        self.engine = self.ui.engine
        self.engine.access = Access(p.lib.base,self.root)
        self.engine.job = Mock()
        self.store = self.engine.store
        self.plan = Plan("Saved <check>","python --version",str(self.root))
        self.key = self.store.save(self.plan)
        self.prepared = (1,2,[[sys.executable,"--version"]])
        self.mock = patch.object(Plan,"prepare",return_value=self.prepared)
        self.prepare = self.mock.start()
        self.addCleanup(self.mock.stop)
        guard = patch.object(jobs,"registration",return_value=nullcontext())
        guard.start()
        self.addCleanup(guard.stop)

    def enable(self,rule=None):
        self.engine.enable(self.key,self.plan,rule or jobs.Rule(),jobs.approved(self.plan,self.prepared),None)

    def due(self):
        with self.store.db() as db:
            db.execute("UPDATE schedules SET due=?",(int(time.time())-1,))

    def press(self,key):
        render(self.s,False)
        self.s.apply(key)
        return render(self.s,True)

    def test_navigation(self):
        self.s.projects.automation.open()
        self.assertIn("Saved &lt;check&gt;",self.press("schedules"))
        self.press("schedule-1")
        self.press("set-minutes-15")
        self.assertIn("Allow unattended",self.press("schedule-review"))
        self.engine.job.sync.assert_not_called()
        self.press("cancel-schedule")
        self.press("schedule-review")
        self.assertIn("1 active",self.press("enable-schedule"))
        self.engine.job.sync.assert_called_once_with(True)
        self.press("schedule-1")
        self.press("pause-schedule")
        self.engine.job.sync.assert_called_with(False)
        self.press("history-runs")
        self.s.back()
        self.assertEqual(self.s.page,"schedules")
        self.press("schedule-1")
        self.press("remove-schedule")
        self.assertFalse(self.engine.rows())

    def test_failed_registration(self):
        self.engine.job.sync.side_effect = ValueError("Unavailable")
        with self.assertRaises(ValueError):
            self.enable()
        self.assertFalse(self.engine.rows())

    def test_persistence_and_edit_guards(self):
        self.enable()
        another = jobs.Scheduler(Store(self.root),self.engine.access)
        self.assertTrue(another.any_active())
        with self.assertRaises(ValueError):
            self.store.save(replace(self.plan,text="pwd"),self.key,self.plan)
        with self.assertRaises(ValueError):
            self.store.remove(self.key,self.plan)
        with self.assertRaises(ValueError):
            self.engine.disable(self.key,"stale")
        self.engine.job.sync.side_effect = ValueError("Unavailable")
        self.engine.disable(self.key,self.engine.rows()[self.key][3])
        self.assertFalse(another.any_active())
        self.store.remove(self.key,self.plan)
        self.assertFalse(self.engine.rows())

    def test_no_overlap_or_duplicate(self):
        self.enable()
        self.due()
        with patch.object(jobs,"execute",return_value="Completed") as run:
            self.engine.check()
            self.engine.check()
            run.assert_called_once()
        self.assertTrue(self.engine.any_active())
        self.assertTrue(self.engine.last_check())
        self.assertEqual(self.engine.history()[0][3],"Completed")

    def test_stale_review(self):
        with self.assertRaises(ValueError):
            self.engine.enable(self.key,self.plan,jobs.Rule("daily"),jobs.approved(self.plan,self.prepared),None,1)
        self.engine.job.sync.assert_not_called()

    @unittest.skipUnless(os.name=="posix","Linux process groups")
    def test_running_revocation(self):
        token = Mock(side_effect=[True,False])
        result = jobs.execute(self.plan,[[sys.executable,"-I","-c","import time;time.sleep(12)"]],token)
        self.assertEqual(result,"Cancelled")

    def test_single_delivery(self):
        self.enable(jobs.Rule("once",date="2099-01-01"))
        self.due()
        with patch.object(jobs,"execute",return_value="Completed") as run:
            self.engine.check()
            self.engine.check()
            run.assert_called_once()
        self.assertFalse(self.engine.any_active())
        self.engine.job.sync.assert_called_with(False)
        self.assertEqual(self.engine.rows()[self.key][2],"finished")

    def test_interruption(self):
        self.enable(jobs.Rule("once",date="2099-01-01"))
        self.due()
        self.engine.claim(self.key,int(time.time()))
        self.engine.check()
        self.assertEqual(self.engine.history()[0][3],"Interrupted")
        self.assertFalse(self.engine.any_active())

    def test_changed_folder(self):
        self.enable()
        self.due()
        self.prepare.return_value = (1,3,self.prepared[2])
        with patch.object(jobs,"execute") as run:
            self.engine.check()
            run.assert_not_called()
        self.assertFalse(self.engine.any_active())
        self.assertEqual(self.engine.rows()[self.key][2],"paused")

    def test_two_schedules(self):
        self.enable()
        second = self.store.save(self.plan)
        self.engine.enable(second,self.plan,jobs.Rule(),jobs.approved(self.plan,self.prepared),None)
        self.engine.job.reset_mock()
        self.engine.disable(self.key,self.engine.rows()[self.key][3])
        self.engine.job.sync.assert_not_called()
        self.assertTrue(self.engine.any_active())
