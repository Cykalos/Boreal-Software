"""Régressions 0.9 : connexion automatique et lectures accélérées, sans HID natif."""
import unittest
from unittest.mock import patch
import tests.test_release08 as release08
from tests.test_remap_app import Bus, ORIGINAL
from offline_app.operation import ObservedTransport
from protocol.remap import assign


class AutoConnectTests(unittest.TestCase):
    setUp=release08.ReleaseGuiTests.setUp;tearDown=release08.ReleaseGuiTests.tearDown;wait_job=release08.ReleaseGuiTests.wait_job
    def _live(self):
        self.w.demo=False;self.w.presence.timer.stop();self.w.state=None;self.w.baseline=None
        self.w.presence.active=False;self.w.presence.auto_blocked=False

    def test_auto_connect_when_keyboard_present(self):
        self._live()
        with patch.object(self.w.presence,'present',return_value=True),patch.object(self.w,'connect_device') as connect:
            self.w.presence.poll()
        connect.assert_called_once_with(auto=True)

    def test_no_auto_connect_without_keyboard(self):
        self._live()
        with patch.object(self.w.presence,'present',return_value=False),patch.object(self.w,'connect_device') as connect:
            self.w.presence.poll()
        connect.assert_not_called()

    def test_single_attempt_per_plug_after_failure(self):
        self._live()
        with patch.object(self.w,'_connect_snapshot',side_effect=ValueError('site ouvert')),patch.object(self.w.presence,'present',return_value=True),patch('offline_app.window.QMessageBox') as box:
            self.w.presence.poll();self.wait_job()
            self.assertIn('site ouvert',self.w.welcome_status.text());box.critical.assert_not_called()
            with patch.object(self.w,'connect_device') as connect:
                self.w.presence.poll();self.w.presence.poll();connect.assert_not_called()
        with patch.object(self.w.presence,'present',return_value=False):self.w.presence.poll()
        with patch.object(self.w.presence,'present',return_value=True),patch.object(self.w,'connect_device') as connect:
            self.w.presence.poll();connect.assert_called_once_with(auto=True)

    def test_auto_connect_success_shows_main_screen(self):
        self._live();self.w.screens.setCurrentIndex(0)
        def snapshot(progress):
            self.w.service.identity=dict(self.w.demo_identity);return ORIGINAL
        with patch.object(self.w,'_connect_snapshot',side_effect=snapshot),patch.object(self.w.presence,'present',return_value=True):
            self.w.presence.poll();self.wait_job()
        self.assertEqual(self.w.screens.currentIndex(),1);self.assertTrue(self.w.presence.active);self.assertEqual(self.w.state,ORIGINAL)

    def test_no_auto_connect_when_already_connected(self):
        self._live();self.w.state=ORIGINAL
        with patch.object(self.w.presence,'present',return_value=True),patch.object(self.w,'connect_device') as connect:
            self.w.presence.poll()
        connect.assert_not_called()


class FastReadTests(unittest.TestCase):
    def test_single_pass_read_before_and_after_write(self):
        bus=Bus();messages=[]
        t=ObservedTransport(bus.device(),[],progress=messages.append,clock=bus.clock,sleeper=lambda x:setattr(bus.clock,'value',bus.clock.value+x))
        t.read_snapshot(passes=1)
        target=assign(ORIGINAL,'default',59,bytes.fromhex('00140000'),set(range(132)))
        t.send_approved(target,'OUI');actual=t.read_snapshot(passes=1)[0]
        self.assertEqual(actual,target);self.assertIn('Relecture 1/1',messages)
        layer_requests=[e for e in t.journal if e['direction']=='OUT' and e.get('request')=='default_layer']
        self.assertEqual(len(layer_requests),2)

    def test_connection_read_still_double(self):
        bus=Bus();t=ObservedTransport(bus.device(),[],clock=bus.clock,sleeper=lambda x:None)
        t.read_snapshot()
        self.assertEqual(len([e for e in t.journal if e['direction']=='OUT' and e.get('request')=='default_layer']),2)
        self.assertEqual(len([e for e in t.journal if e['direction']=='OUT' and e.get('request')=='identification']),2)

    def test_invalid_passes_refused(self):
        bus=Bus();t=ObservedTransport(bus.device(),[],clock=bus.clock)
        with self.assertRaises(ValueError):t.read_snapshot(passes=3)

    def test_windows(self):
        bus=Bus();t=ObservedTransport(bus.device(),[],clock=bus.clock)
        self.assertEqual((t.quiet_ms,t.drain_ms),(50,5))


if __name__=='__main__':unittest.main()
