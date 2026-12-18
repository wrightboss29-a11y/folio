import unittest
from unittest.mock import patch
from types import SimpleNamespace

from backend.worker_heartbeat import WorkerHeartbeat
from backend.server import Handler
from backend.diagnostics import worker_status
from backend.providers import Collector


class WorkerHeartbeatTests(unittest.TestCase):
    def test_discovery_failure_survives_status_write_failure_and_records_cycle(self):
        collector=Collector(SimpleNamespace())
        heartbeat=WorkerHeartbeat();collector.discovery_heartbeats['search:gdelt']=heartbeat
        collector.error=lambda *args: (_ for _ in ()).throw(RuntimeError('storage unavailable'))
        collector.stop=SimpleNamespace(is_set=lambda:False,wait=lambda delay:True)
        calls=[]
        def poll():
            calls.append(1)
            collector.stop.is_set=lambda:True
            raise RuntimeError('poll failed')
        collector.run_discovery(poll,'search:gdelt','GDELT')
        self.assertEqual(len(calls),1)
        self.assertEqual(heartbeat.snapshot(180)['consecutive_failures'],1)

    def test_repeated_failures_degrade_readiness_and_recovery_clears_it(self):
        heartbeat=WorkerHeartbeat()
        for _ in range(3):heartbeat.start();heartbeat.finish(False)
        thread=SimpleNamespace(is_alive=lambda:True)
        collector=SimpleNamespace(thread=thread,live_thread=thread,heartbeat=heartbeat,discovery_threads={})
        research=SimpleNamespace(thread=thread,heartbeat=WorkerHeartbeat(),semantic_news=SimpleNamespace(thread=thread))
        push=SimpleNamespace(thread=thread,heartbeat=WorkerHeartbeat())
        app=SimpleNamespace(network=True,collector=collector,research=research,push=push)
        self.assertEqual(worker_status(app)[0]['state'],'failing')
        heartbeat.start();heartbeat.finish(True)
        self.assertEqual(worker_status(app)[0]['state'],'running')

    def test_readiness_separates_alive_from_ready_without_worker_details(self):
        handler=object.__new__(Handler);handler.path='/api/ready'
        handler.server=SimpleNamespace(app=SimpleNamespace(network=True,_closing=False))
        output=[];handler.send=lambda status,data=None,headers=None:output.append((status,data,headers))
        workers=[{'label':name,'state':'running'} for name in ('Company and SEC monitor','Reports and research','Notification delivery')]
        with patch('backend.server.worker_status',return_value=workers):handler.do_GET()
        self.assertEqual(output[-1][0],200);self.assertTrue(output[-1][1]['ready']);self.assertNotIn('workers',output[-1][1])
        workers[0]['state']='stalled'
        with patch('backend.server.worker_status',return_value=workers):handler.do_GET()
        self.assertEqual(output[-1][0],503);self.assertEqual(output[-1][2]['Cache-Control'],'no-store')
        with patch('backend.server.worker_status',side_effect=RuntimeError('private')):handler.do_GET()
        self.assertEqual(output[-1][0],503);self.assertNotIn('private',str(output[-1][1]))

    @patch('backend.worker_heartbeat.time.monotonic')
    def test_active_stall_completion_and_failure_recovery(self, clock):
        heartbeat = WorkerHeartbeat()
        clock.return_value = 10
        heartbeat.start()
        clock.return_value = 911
        self.assertTrue(heartbeat.snapshot(900)['stalled'])
        heartbeat.finish(False)
        self.assertEqual(heartbeat.snapshot(900)['consecutive_failures'], 1)
        self.assertEqual(heartbeat.snapshot(900)['last_duration_seconds'], 901)
        clock.return_value = 920
        heartbeat.start()
        clock.return_value = 921
        heartbeat.finish(True)
        self.assertEqual(heartbeat.snapshot(900)['consecutive_failures'], 0)
        clock.return_value = 1822
        self.assertTrue(heartbeat.snapshot(900)['stalled'])


if __name__ == '__main__':
    unittest.main()
