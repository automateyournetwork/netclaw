"""Canned read-only `show` output for the pyATS member tests (no device, no pyATS needed)."""
GOOD = {
    "show interfaces status err-disabled": "Port      Name               Status       Reason               Err-disabled Vlans\n",
    "show switch": ("Switch/Stack Mac Address : 0011.2233.4455 - Local Mac Address\n"
                    "                                           H/W   Current\n"
                    "Switch#  Role   Mac Address     Priority Version  State\n"
                    "-------------------------------------------------------\n"
                    "*1       Active 0011.2233.4455     15     V01     Ready\n"),
    "show ip ssh": "SSH Enabled - version 2.0\nAuthentication methods:publickey,keyboard-interactive,password\n",
    "show version | include uptime is": "cat9300 uptime is 3 days, 4 hours, 12 minutes\n",
    "show processes cpu | include CPU utilization": "CPU utilization for five seconds: 4%/0%; one minute: 3%; five minutes: 3%\n",
    "show processes memory | include Processor Pool": "Processor Pool Total: 3920256320 Used:  530000000 Free: 3390256320\n",
    "show environment temperature": ("Switch 1: SYSTEM TEMPERATURE is OK\nInlet Temperature Value: 29 Degree Celsius\n"
                                     "Temperature State: GREEN\nYellow Threshold : 46 Degree Celsius\n"),
    "show ip interface brief": ("Interface              IP-Address      OK? Method Status                Protocol\n"
                                "Vlan1                  unassigned      YES unset  administratively down down\n"
                                "GigabitEthernet0/0     172.31.254.1    YES manual up                    up\n"
                                "GigabitEthernet1/0/1   unassigned      YES unset  down                  down\n"),
    "show ntp status": "Clock is synchronized, stratum 3, reference is 10.0.0.1\n",
    "dir crashinfo:": ("Directory of crashinfo:/\n\n    11  drwx           4096  Dec 1 2026 10:00:00 +00:00  tracelogs\n"
                       "    12  -rw-           1200  Dec 1 2026 10:00:00 +00:00  notes.txt\n\n1 file\n"),
    "show running-config | include ^aaa (new-model|authentication login)": "aaa new-model\naaa authentication login default local\n",
}
FEEDS = {"syslog": {"status": "ok"}, "snmp-trap": {"status": "ok"}, "telemetry": {"status": "ok"}, "restconf": {"status": "ok"}}
