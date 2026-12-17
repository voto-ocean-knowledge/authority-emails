"""
Generate vessels.json, the platform/instrument metadata read by auth_email.py.

Edit the tables below, then run:
    python build_vessels.py

Each acoustic sensor is defined once in SENSORS and referenced by key from the platforms.
"""
import json
from pathlib import Path

OUTPUT = Path(__file__).resolve().parent / "vessels.json"

ADCP_DESCRIPTION = ("Acoustic Doppler Current Profiler. 4 transducers pinging in parallel. "
                    "Scientific instrument for measuring ocean currents.")

SENSORS = {
    "uld": {
        "manufacturer": "Novega Maritime",
        "model": "PT9 Ninety",
        "band": "Narrowband",
        "frequency": "37.5 kHz (+/- 1kHz)",
        "pinging": "0.9 pulses/s",
        "type": "ULD",
        "description": "Underwater Locating Device for locating the instrument in case of fault",
        "url": "https://www.novega-sea.com/en/pt9-ninety.html",
    },
    "glider_adcp": {
        "manufacturer": "Nortek",
        "model": "Glider1000 AD2CP",
        "band": "25% Broadband (875kHz and 1125kHz)",
        "frequency": "1000 kHz",
        "pinging": "4 pings over 1 second every 10 seconds",
        "type": "ADCP",
        "description": ADCP_DESCRIPTION,
        "url": "https://www.nortekgroup.com/products/signature-1000",
    },
    "altimeter": {
        "manufacturer": "Alseamar",
        "model": "Altimeter",
        "band": "Narrowband",
        "frequency": "675 kHz",
        "pinging": "Burst of three pings every 10 or 20 seconds during descent",
        "type": "Altimeter",
        "description": ("Bottom detection/avoidance sensor. The altimeter first samples every 20 seconds "
                        "during descents, and then every 10 seconds after first detecting the sea floor. "
                        "The altimeter is not active during ascents."),
    },
    "signature250": {
        "manufacturer": "Nortek",
        "model": "Signature 250",
        "band": "25% Broadband (875kHz and 1125kHz)",
        "frequency": "250 kHz",
        "pinging": "4 pings over 1 second every 10 seconds",
        "type": "ADCP",
        "description": ADCP_DESCRIPTION,
        "url": "https://www.nortekgroup.com/products/signature250",
    },
}

# Common sensor fits; order is the order they are listed in the report
ADCP_FIT = ["uld", "glider_adcp"]
ALTIMETER_FIT = ["altimeter", "uld"]

GLIDER_DESCRIPTION = (
    "a autonomous underwater platform that profiles the water column. By adjusting its buoyancy it will "
    "either sink or rise, which will make it glide through the water. One dive typically consist of several "
    "profiles, where the glider turns a few meters from the seabed or ocean surface before finally surfacing "
    "to send data. All this makes the platform very energy efficient, a mission generally last for one to two months. "
    "VOTO use the SeaExplorer gliders to collect scientific data about the ocean water column, typical "
    "parameters that we collect are: Temperature, Salinity, Pressure, Oxygen, Chlorofyll, Phycocyanin and "
    "Current speed and direction. "
)

GLIDER_NOISE = (
    "In addition to the acoustic instruments, the glider also produce noise when moving internal actuators, "
    "pumps & motors. A common pattern is to perform 2-10 cycles before surfacing where each cycle consists of: "
    "1. Descent phase, 2. Intermediate phase a few meters from the seafloor, 3. Ascent phase. During ascent "
    "and descent the pump and internal actuators are triggered frequently but for short periods as the glider "
    "adjusts its speed and angle. However when the glider is switching to ascent or descent (intermediate "
    "phase) they will run for several seconds. "
)

SHW_NOISE = (
    "The SeaExplorer200, denoted in the serial by SHW, are equipped with two two-blade propellers in the aft which are capable "
    "of rotating at a maximum of 1000 rpm when activated. These propellers are generally turned off and "
    "used only when horizontal progress is needed."
)

SEA_NOISE = (
    "The SeaExplorer1000, denoted in the serial by SEA, does not have any external moving parts, such as propellers or moving fins."
)

# Glider id prefix: model-specific sentence appended to GLIDER_NOISE
NOISE_BY_PREFIX = {
    "SHW": SHW_NOISE,
    "SEA": SEA_NOISE,
}


def glider_noise(pid):
    """GLIDER_NOISE followed by the extension for the glider's model (by id prefix)."""
    for prefix, extra in NOISE_BY_PREFIX.items():
        if pid.startswith(prefix):
            return GLIDER_NOISE + extra
    return GLIDER_NOISE.rstrip()


# platform id: (name, WMO ID, sensor fit)
GLIDERS = {
    "SEA044": ("Martorn", "6801672", ADCP_FIT),
    "SEA045": ("Kvanne", "6801673", ADCP_FIT),
    "SEA055": ("Kaprifol", "6801674", ADCP_FIT),
    "SEA056": ("Trift", "6801675", ADCP_FIT),
    "SEA061": ("Vass", "6801706", ALTIMETER_FIT),
    "SEA063": ("Ljung", "6801707", ADCP_FIT),
    "SEA066": ("Saltarv", "6801505", ADCP_FIT),
    "SEA067": ("Marviol", "6801507", ADCP_FIT),
    "SEA068": ("Aster", "6801602", ADCP_FIT),
    "SEA069": ("Kalmus", "6801506", ADCP_FIT),
    "SEA070": ("Scratch", "NA", ADCP_FIT),
    "SEA076": ("Fibbla", "6801665", ADCP_FIT),
    "SEA077": ("Smilla", "8901050", ADCP_FIT),
    "SEA078": ("Vresros", "8901000", ADCP_FIT),
    "SEA079": ("Loka", "8901001", ADCP_FIT),
    "SHW001": ("SHW001", "8901081", ADCP_FIT),
    "SHW002": ("Ekman", "8901183", ADCP_FIT),
    "SHW003": ("Carson", "8901204", ADCP_FIT),
    "SHW004": ("Rossby", "8901228", ADCP_FIT),
}

SAILBUOYS = ["SB2016D", "SB2017D", "SB2120D", "SB2121D"]

MOORINGS = {
    "AD2CP_105630": {
        "name": "AD2CP SN105630",
        "wmo": "N/A",
        "mounting": "trawl cage",
        # NB: copied from the glider description; needs rewriting for a bottom-mounted ADCP
        "description": GLIDER_DESCRIPTION.replace("a autonomous underwater platform", "a bottom mounted", 1),
        "noise": ("In addition to the acoustic instruments, the mooring should not produce any additional "
                  "noise, except during deployment & recovery where acoustic releases are briefly in use."),
        "sensors": ["signature250"],
    },
}


def sensors(keys):
    return [dict(SENSORS[k]) for k in keys]


def build():
    glider = {
        "manufacturer": "Alseamar",
        "model": "SeaExplorer",
        "description": GLIDER_DESCRIPTION,
        "noise": GLIDER_NOISE,
    }
    for pid, (name, wmo, fit) in GLIDERS.items():
        glider[pid] = {"name": name, "wmo": wmo, "noise": glider_noise(pid), "sensors": sensors(fit)}

    sailbuoy = {
        "manufacturer": "Offshore Sensing",
        "model": "Sailbuoy",
        "description": "Autonomous drifting surface platform, it has no propellers and only moves the sail and rudder with actuators",
        "additional": "",
    }
    for pid in SAILBUOYS:
        sailbuoy[pid] = {"name": "N/A", "sensors": []}  # no acoustic instruments

    moorings = {pid: {**m, "sensors": sensors(m["sensors"])} for pid, m in MOORINGS.items()}

    return {"glider": glider, "sailbuoy": sailbuoy, "moorings": moorings}

def vessels_to_json():
    with open(OUTPUT, "w") as f:
        json.dump(build(), f, indent=4)
        f.write("\n")
    print(f"Wrote {OUTPUT}")


if __name__ == "__main__":
    vessels_to_json()