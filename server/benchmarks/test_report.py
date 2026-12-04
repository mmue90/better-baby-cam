import tempfile
import unittest
from pathlib import Path
from report import summarize, write


class ReportTests(unittest.TestCase):
    def test_loss_and_quantile(self):
        traffic={"streams":[{"sent":100,"received":98,"rtt_ms":[1,2,3,4],
                             "jitter_ms":.5,"duplicates":1,"reordered":2,"invalid":0}]}
        result=summarize(traffic,1,1)
        self.assertEqual(result["loss_pct"],2)
        self.assertEqual(result["rtt_p95_ms"],4)
        self.assertEqual(result["offered_mbps"],.96)

    def test_partial_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            row={"mode":"udp","route":"dual","streams":8,"status":"capacity_rejected"}
            write(tmp,{"image_id":"test","image_bytes":100,"machine":"test","cpu":"test"},[row],[{}])
            for name in ("results.json","results.csv","report.md","charts.svg"):
                self.assertTrue((Path(tmp)/name).is_file())
            self.assertIn("capacity_rejected",(Path(tmp)/"report.md").read_text())


if __name__=="__main__":
    unittest.main()
