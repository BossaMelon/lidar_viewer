import json
import unittest

from lidar_viewer.et30x_network import check_et30x_network, parse_ifconfig


VALID_IFCONFIG = """\
en11: flags=8843<UP,BROADCAST,RUNNING,SIMPLEX,MULTICAST> mtu 1500
\tinet 10.221.5.52 netmask 0xffffff00 broadcast 10.221.5.255
\tstatus: active
vlan0: flags=8843<UP,BROADCAST,RUNNING,SIMPLEX,MULTICAST> mtu 1500
\tinet 10.127.2.101 netmask 0xffffff00 broadcast 10.127.2.255
\tvlan: 127 parent interface: en11
\tstatus: active
vlan1: flags=8843<UP,BROADCAST,RUNNING,SIMPLEX,MULTICAST> mtu 1500
\tinet 10.23.2.101 netmask 0xffffff00 broadcast 10.23.2.255
\tvlan: 23 parent interface: en11
\tstatus: active
vlan2: flags=8843<UP,BROADCAST,RUNNING,SIMPLEX,MULTICAST> mtu 1500
\tinet 10.24.2.101 netmask 0xffffff00 broadcast 10.24.2.255
\tvlan: 24 parent interface: en11
\tstatus: active
"""


class ET30XNetworkTests(unittest.TestCase):
    def test_valid_vlan_interfaces_are_accepted(self):
        def run(command):
            self.assertEqual(command, ("/sbin/ifconfig", "-a"))
            return VALID_IFCONFIG

        state = check_et30x_network(
            nm_host_ip="10.127.2.101",
            control_host_ip="10.23.2.101",
            pointcloud_host_ip="10.24.2.101",
            run=run,
        )

        self.assertEqual(state.parent, "en11")
        self.assertIn("VLAN 23 10.23.2.101@vlan1", state.summary())

    def test_untagged_aliases_are_rejected_before_active_control(self):
        untagged = """\
en11: flags=8843<UP,BROADCAST,RUNNING,SIMPLEX,MULTICAST> mtu 1500
\tinet 10.127.2.101 netmask 0xffffff00 broadcast 10.127.2.255
\tinet 10.23.2.101 netmask 0xffffff00 broadcast 10.23.2.255
\tinet 10.24.2.101 netmask 0xffffff00 broadcast 10.24.2.255
\tstatus: active
"""

        with self.assertRaises(RuntimeError) as raised:
            check_et30x_network(
                nm_host_ip="10.127.2.101",
                control_host_ip="10.23.2.101",
                pointcloud_host_ip="10.24.2.101",
                run=lambda _command: untagged,
            )

        message = str(raised.exception)
        self.assertIn("untagged alias on en11", message)
        self.assertIn("sudo ifconfig en11 -alias 10.23.2.101", message)

    def test_missing_vlans_identify_usb_ethernet_and_print_commands(self):
        ethernet_report = json.dumps(
            {"SPEthernetDataType": [{"spethernet_BSD_Device_Name": "en11"}]}
        )

        def run(command):
            if command == ("/sbin/ifconfig", "-a"):
                return "en11: flags=8843<UP,BROADCAST,RUNNING,SIMPLEX,MULTICAST> mtu 1500\n\tstatus: active\n"
            return ethernet_report

        with self.assertRaises(RuntimeError) as raised:
            check_et30x_network(
                nm_host_ip="10.127.2.101",
                control_host_ip="10.23.2.101",
                pointcloud_host_ip="10.24.2.101",
                run=run,
            )

        message = str(raised.exception)
        self.assertIn("Radar-facing Ethernet detected as en11", message)
        self.assertIn("sudo ifconfig vlan1 vlan 23 vlandev en11", message)
        self.assertIn("did not modify network settings or send Active control", message)

    def test_parser_keeps_vlan_parent_and_status(self):
        interfaces = {interface.name: interface for interface in parse_ifconfig(VALID_IFCONFIG)}

        self.assertEqual(interfaces["vlan2"].vlan_id, 24)
        self.assertEqual(interfaces["vlan2"].parent, "en11")
        self.assertTrue(interfaces["vlan2"].active)

    def test_inactive_existing_vlans_do_not_suggest_recreation(self):
        inactive = VALID_IFCONFIG.replace("status: active", "status: inactive")

        with self.assertRaises(RuntimeError) as raised:
            check_et30x_network(
                nm_host_ip="10.127.2.101",
                control_host_ip="10.23.2.101",
                pointcloud_host_ip="10.24.2.101",
                run=lambda _command: inactive,
            )

        message = str(raised.exception)
        self.assertIn("physical link on en11 is inactive", message)
        self.assertIn("no VLAN recreation is needed", message)
        self.assertNotIn("sudo ifconfig vlan0 create", message)


if __name__ == "__main__":
    unittest.main()
