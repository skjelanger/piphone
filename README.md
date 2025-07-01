# Rotary Phone Audio Guestbook

![Rotary Phone Setup](images/piphone.jpg)

## Hardware configuration

1. Follow the section for detailed instructions on wiring your rotary phone to the Raspberry Pi.

_Note: This is a crucial first step before proceeding to software installation._

## Installation
With your hardware prepared, get a suitable image of the Raspbery Pi Software, using raspberry pi imager.

1. Download a suitable raspberry pi image
2. Flash the image to an SD card using Raspberry Pi Imager or BalenaEtcher:
3. Configure the following credentials when prompted:
   ```bash
   username: admin
   password: password
   ```
4. Set up your WiFi network connection
5. Insert the SD card into your Raspberry Pi and power it on
6. Manually install the required dependencies:
```bash
sudo apt update
sudo apt install -y \
    libttspico-utils \
    python3-pip \
    sox \
    alsa-utils \
    git \
    libgpiod2 \
    libatlas-base-dev
```

7. Then install the required Python dependencies from the pyproject.toml in a virtual environment:
```bash
cd /home/admin/rotary-phone-audio-guestbook
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```
8. This project uses pico2wave for text-to-speech playback, install using the following commands,

```bash
sudo apt update
sudo apt install libttspico-utils
```

## Configuring perisent USB Audio Volume (Mic + Speaker)
In order to set the volume of the USB interface, you migt have to do the following.

1. Create a Custom Systemd Service file
```bash
sudo nano /etc/systemd/system/set-usb-audio-volume.service
```
Then paste the following:
```bash
[Unit]
Description=Force USB Audio Mixer Levels
After=multi-user.target

[Service]
Type=oneshot
ExecStart=/usr/bin/amixer -c 2 sset Mic 60%
ExecStartPost=/usr/bin/amixer -c 2 sset PCM 100%

[Install]
WantedBy=multi-user.target
```

Make sure the full path to amixer is used (check with which amixer if unsure).

2. Enable and Apply the Service
```bash
sudo systemctl daemon-reload
sudo systemctl enable set-usb-audio-volume.service
sudo systemctl start set-usb-audio-volume.service
```

3. Reboot and Confirm
sudo reboot

After reboot, check that the setting are applied correctly.
```bash
amixer -c 2 sget Mic
amixer -c 2 sget PCM
```

## Checking logs
The logs can be accessed using
```bash
journalctl -u audioGuestBook.service --no-pager --output=short-iso
journalctl -u audioGuestBookWebServer.service --no-pager --output=short-iso
```

## Acknowledgements

This project is forked and adapted from the excellent original work by [nickpourazima](https://github.com/nickpourazima/rotary-phone-audio-guestbook).

Changes have been made to extend, customize, and enhance the original functionality to suit new requirements.

## License

This project is licensed under the MIT License. Portions of the code are derived from [nickpourazima's project](https://github.com/nickpourazima/rotary-phone-audio-guestbook), which is also licensed under MIT.


