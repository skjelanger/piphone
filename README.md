# Persist USB Audio Volume (Mic + Speaker)
1. Create a Custom Systemd Service
sudo nano /etc/systemd/system/set-usb-audio-volume.service
Paste the following:

[Unit]
Description=Force USB Audio Mixer Levels
After=multi-user.target

[Service]
Type=oneshot
ExecStart=/usr/bin/amixer -c 2 sset Mic 60%
ExecStartPost=/usr/bin/amixer -c 2 sset PCM 100%

[Install]
WantedBy=multi-user.target
Make sure the full path to amixer is used (check with which amixer if unsure).

2. Enable and Apply the Service
sudo systemctl daemon-reload
sudo systemctl enable set-usb-audio-volume.service
sudo systemctl start set-usb-audio-volume.service

3. Reboot and Confirm
sudo reboot

After reboot, check:
amixer -c 2 sget Mic
amixer -c 2 sget PCM


# Rotary Phone Audio Guestbook

This project transforms a rotary phone into a voice recorder for special events such as a wedding audio guestbook.


- [Rotary Phone Audio Guestbook](#rotary-phone-audio-guestbook)
  - [Background](#background)
  - [Materials](#materials)
  - [Setup](#setup)
    - [Prepare Your Rotary Phone](#prepare-your-rotary-phone)
    - [Download and Install the Custom Image](#download-and-install-the-custom-image)
    - [Initial Configuration](#initial-configuration)
  - [Software](#software)
  - [Development](#development)
  - [Support](#support)
  - [Star History](#star-history)



## Setup

### Prepare Your Rotary Phone

1. Follow the section for detailed instructions on wiring your rotary phone to the Raspberry Pi.

_Note: This is a crucial first step before proceeding to software installation._

### Download and Install the Custom Image

With your hardware prepared, install the custom Raspberry Pi image that contains all necessary software:

1. Download the [latest release](https://github.com/nickpourazima/rotary-phone-audio-guestbook/releases)
2. Extract the .gz file: `gunzip rpizero_rotary_phone_audio_guestbook_v<latest>_imagebackup.img.gz`
3. Flash the image to an SD card using Raspberry Pi Imager or BalenaEtcher:
4. Configure the following credentials when prompted:
   ```bash
   username: admin
   password: password
   ```
5. Set up your WiFi network connection
6. Insert the SD card into your Raspberry Pi and power it on

### Initial Configuration

Once you've completed the hardware setup and installed the image:

1. Boot up your Raspberry Pi and allow it a minute to initialize
2. Navigate to `<RPI_IP>:8080` in a web browser to access the control interface:
3. Visit the Settings page to customize your configuration:


