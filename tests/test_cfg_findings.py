import json
import shutil
import tempfile
import unittest
from pathlib import Path

from automotive_workbench.cfg_findings import locate_findings, verify_findings

XML = """<DaVinciExecutionReport>
<ValidationResults fatalerrors="0" errors="2" warnings="0" improvements="0" infos="0">
<ValidationResultId id="1" origin="Demo">
<ValidationResult severity="Error"><ErroneousCEs>
<CE><Object>/Demo/Com/PacketA[0:ComIPduDirection]</Object>
<Definition>/Synthetic/ComIPdu/ComIPduDirection</Definition><Type>parameter</Type></CE>
</ErroneousCEs></ValidationResult>
<ValidationResult severity="Error"/>
</ValidationResultId></ValidationResults>
</DaVinciExecutionReport>"""


class FindingTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        shutil.copytree(
            Path(__file__).parent / "fixtures/ecuc-communication", root / "test project"
        )
        self.project = root / "test project/demo.dpa"
        self.project.write_text(
            self.project.read_text(encoding="utf-8").replace(
                "<ProjectAssistant>",
                '<ProjectAssistant Version="5.22"><Environment>'
                "<Compiler>Tasking</Compiler><SipIds><SipId>ABC</SipId></SipIds></Environment>",
            ),
            encoding="utf-8",
        )
        self.report = root / "validation.xml"
        self.report.write_text(XML, encoding="utf-8")
        self.log = root / "run.log"
        self.log.write_text(
            "INFO  - DaVinci Configurator Console Application 5.22\n"
            f"INFO  - Commandline arguments: --project {self.project.resolve()} --validate "
            f"--reportFile {self.report.resolve()} --logfile {self.log.resolve()}\n"
            "INFO  - Package license: ABC\n",
            encoding="utf-8",
        )
        self.output = root / "findings.json"

    def locate(self):
        return locate_findings(self.project, self.report, self.log, self.output)

    def test_exact_parameter_and_missing_evidence(self) -> None:
        result = self.locate()
        self.assertEqual(result["status"], "attention-required")
        self.assertEqual(result["project_identity"]["compiler"], "Tasking")
        self.assertEqual(result["locations"], {"located": 1, "unresolved": 1})
        source = result["findings"][0]["objects"][0]["source"]
        self.assertEqual(source["file"], "modules.arxml")
        self.assertIn("PARAMETER-VALUES[1]", source["xpath"])
        self.assertEqual(verify_findings(self.output)["status"], "passed")
        module = self.project.with_name("modules.arxml")
        module.write_bytes(module.read_bytes() + b" ")
        with self.assertRaisesRegex(ValueError, "differs"):
            verify_findings(self.output)

    def test_wrong_definition_or_index_does_not_bind(self) -> None:
        for changed in (
            XML.replace("/Synthetic/", "/Other/"),
            XML.replace("[0:", "[1:"),
        ):
            self.report.write_text(changed, encoding="utf-8")
            self.assertEqual(self.locate()["locations"], {"unresolved": 2})

    def test_log_must_match_command_version_and_package(self) -> None:
        original = self.log.read_text(encoding="utf-8")
        for value in (
            "ABC",
            "5.22",
            "demo.dpa",
            "validation.xml",
            "--validate",
            "run.log",
        ):
            self.log.write_text(original.replace(value, "wrong"), encoding="utf-8")
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.locate()

    def test_altered_report_and_source_overwrite_rejected(self) -> None:
        self.locate()
        result = json.loads(self.output.read_bytes())
        result["findings"] = []
        self.output.write_text(json.dumps(result), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "differs"):
            verify_findings(self.output)
        self.output = self.project.with_name("modules.arxml")
        with self.assertRaises(ValueError):
            self.locate()

    def test_reference_without_value_is_still_locatable(self) -> None:
        modules = self.project.with_name("modules.arxml")
        modules.write_bytes(
            modules.read_bytes().replace(
                b"<VALUE-REF>/Demo/Com/ValueA</VALUE-REF>", b""
            )
        )
        self.report.write_text(
            XML.replace("ComIPduDirection", "ComIPduSignalRef"), encoding="utf-8"
        )
        source = self.locate()["findings"][0]["objects"][0]["source"]
        self.assertIn("REFERENCE-VALUES[1]", source["xpath"])

    def test_resource_selection_and_per_setting_clocks_are_snapshot_evidence(
        self,
    ) -> None:
        self.assertEqual(self.locate()["mcal"]["resources"], [])
        modules = self.project.with_name("modules.arxml")
        collection = self.project.with_name("collection.arxml")
        collection.write_bytes(
            collection.read_bytes()
            .replace(b"/Demo/Com<", b"/Demo/Resource<")
            .replace(b"/Demo/EcuC<", b"/Demo/Mcu<")
        )
        blocks = []
        for module, container, parameter, value in [
            ("Resource", "ResourceGeneral", "ResourceSubderivative", "s32k148_lqfp144"),
            (
                "Mcu",
                "McuModuleConfiguration/McuClockSettingConfig/McuPeripheralClockConfig",
                "McuPerName",
                "FTM4",
            ),
        ]:
            definition = f"/Vendor/{module}/{container}"
            blocks.append(f"""<ECUC-MODULE-CONFIGURATION-VALUES>
              <SHORT-NAME>{module}</SHORT-NAME><DEFINITION-REF>/Vendor/{module}</DEFINITION-REF>
              <CONTAINERS><ECUC-CONTAINER-VALUE>
              <SHORT-NAME>Entry</SHORT-NAME><DEFINITION-REF>{definition}</DEFINITION-REF>
              <PARAMETER-VALUES><ECUC-TEXTUAL-PARAM-VALUE>
                <DEFINITION-REF>{definition}/{parameter}</DEFINITION-REF><VALUE>{value}</VALUE>
              </ECUC-TEXTUAL-PARAM-VALUE></PARAMETER-VALUES>
              </ECUC-CONTAINER-VALUE></CONTAINERS></ECUC-MODULE-CONFIGURATION-VALUES>""")
        modules.write_bytes(
            modules.read_bytes().replace(
                b"<ELEMENTS>", ("<ELEMENTS>" + "".join(blocks)).encode()
            )
        )
        result = self.locate()
        (resource,) = result["mcal"]["resources"]
        self.assertEqual(resource["value"], "s32k148_lqfp144")
        self.assertEqual(resource["source"]["object_path"], "/Demo/Resource/Entry")
        (clock,) = result["mcal"]["peripheral_clocks"]
        self.assertEqual(clock["names"], ["FTM4"])
        self.assertEqual(clock["source"]["object_path"], "/Demo/Mcu/Entry")
        self.assertEqual(verify_findings(self.output)["status"], "passed")

    def test_duplicate_result_sections_are_rejected(self) -> None:
        self.report.write_text(
            XML.replace(
                "</DaVinciExecutionReport>",
                "<ValidationResults/></DaVinciExecutionReport>",
            ),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "ValidationResults"):
            self.locate()

    def test_explicit_generation_is_distinguished_from_validation(self) -> None:
        self.assertEqual(self.locate()["operation"], "validate")
        self.log.write_bytes(
            self.log.read_bytes().replace(b"--validate", b"--generate")
        )
        with self.assertRaisesRegex(ValueError, "differs"):
            verify_findings(self.output)
        self.assertEqual(self.locate()["operation"], "generate")
        self.assertEqual(
            verify_findings(self.output)["cfg_status"], "attention-required"
        )

    def test_hardlinked_output_cannot_overwrite_an_input(self) -> None:
        self.output.hardlink_to(self.report)
        with self.assertRaises(ValueError):
            self.locate()
        self.assertEqual(self.report.read_text(encoding="utf-8"), XML)

    def test_warning_locations_keep_native_status_and_error_counts(self) -> None:
        warnings = XML.replace('errors="2" warnings="0"', 'errors="0" warnings="2"')
        self.report.write_text(
            warnings.replace('severity="Error"', 'severity="Warning"'), encoding="utf-8"
        )
        result = self.locate()
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["locations"], {})
        self.assertEqual(
            result["warnings"][0]["objects"][0]["source"]["file"], "modules.arxml"
        )
        self.assertEqual(
            verify_findings(self.output)["warning_locations"],
            {"located": 1, "unresolved": 1},
        )
