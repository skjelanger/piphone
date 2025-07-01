#! /usr/bin/env python3

import logging
import os
import sys
import threading
import random
import subprocess
import time

from datetime import datetime
from enum import Enum
from pathlib import Path
from signal import pause

import yaml
from gpiozero import Button, Device
from gpiozero.pins.rpigpio import RPiGPIOFactory

from audioInterface import AudioInterface

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
Device.pin_factory = RPiGPIOFactory()


class CurrentEvent(Enum):
    NONE = 0
    HOOK = 1
    RECORDING = 2
    PLAYBACK = 3


class AudioGuestBook:
    """
    Manages the rotary phone audio guest book application.

    This class initializes the application, handles phone hook events, and
    coordinates audio playback and recording based on the phone's hook status.

    Attributes:
        config_path (str): Path to the application configuration file.
        config (dict): Configuration parameters loaded from the YAML file.
        audio_interface (AudioInterface): Interface for audio playback and recording.
    """

    def __init__(self, config_path):
        """
        Initializes the audio guest book application with specified configuration.

        Args:
            config_path (str): Path to the configuration YAML file.
        """
        self.config_path = config_path
        self.config = self.load_config()

        # Check if the recordings folder exists, if not, create it.
        recordings_path = Path(self.config["recordings_path"])
        if not recordings_path.exists():
            logger.info(
                f"Recordings folder does not exist. Creating folder: {recordings_path}"
            )
            recordings_path.mkdir(parents=True, exist_ok=True)
            
        # Check if host messages folder exists, if not create it.
        host_path = Path(self.config["host_messages_path"])
        if not host_path.exists():
            logger.info(f"Host messages folder does not exist. Creating folder: {host_path}")
            host_path.mkdir(parents=True, exist_ok=True)

        self.audio_interface = AudioInterface(
            alsa_hw_mapping=self.config["alsa_hw_mapping"],
            format=self.config["format"],
            file_type=self.config["file_type"],
            recording_limit=self.config["recording_limit"],
            sample_rate=self.config["sample_rate"],
            channels=self.config["channels"],
            mixer_control_name=self.config["mixer_control_name"],
            min_recording_duration=self.config.get("min_recording_duration", 1)  # default to 1 sec if not set
        )
        
        # Warm up audio interface with short silent playback
        try:
            subprocess.run(
                ["aplay", "-D", self.config["alsa_hw_mapping"], "/dev/zero"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=0.2
            )
        except Exception:
            pass

        self.setup_hook()
        self.setup_rotary()
        self.current_digit = None
        self.dialed_digits = []
        self.dial_timer = None
        self.current_event = CurrentEvent.NONE
        self.hotkey = False
        
        # manage last recording 
        self.last_recording_path = None
        self.last_recording_deletable = False
        
        # Processes
        self.tts_process = None
        
    def load_config(self):
        """
        Loads the application configuration from a YAML file.

        Raises:
            FileNotFoundError: If the configuration file does not exist.
        """
        try:
            with open(self.config_path, "r") as f:
                return yaml.safe_load(f)
        except FileNotFoundError as e:
            logger.error(f"Configuration file not found: {e}")
            sys.exit(1)
            

    def setup_hook(self):
        """
        Sets up the phone hook switch with GPIO based on the configuration.

        For NC (Normally Closed) switches:
          - NC switches use pull_up=True (internal pull-up resistor)
          - When the hook is down (on hook), the circuit is CLOSED (button NOT pressed)
          - When the hook is up (off hook), the circuit is OPEN (button IS pressed)

        For NO (Normally Open) switches:
          - NO switches use pull_up=False (internal pull-down resistor)
          - When the hook is down (on hook), the circuit is OPEN (button NOT pressed)
          - When the hook is up (off hook), the circuit is CLOSED (button IS pressed)
        """
        hook_gpio = self.config["hook_gpio"]
        hook_type = self.config["hook_type"]
        invert_hook = self.config.get("invert_hook", False)
        bounce_time = self.config["hook_bounce_time"]

        # Log the configuration for debugging
        logger.info(f"Hook setup: GPIO={hook_gpio}, type={hook_type}, invert={invert_hook}, bounce_time={bounce_time}")

        pull_up = hook_type == "NC"

        # Create button with appropriate pull-up/down resistor
        self.hook = Button(hook_gpio, pull_up=pull_up, bounce_time=bounce_time)
        logger.info(f"Button initialized with pull_up={pull_up}")

        # The combination of hook_type and invert_hook determines the mapping
        if invert_hook:
            # Inverted behavior
            if pull_up:  # NC
                self.hook.when_released = self.off_hook  # Circuit opens (hook up)
                self.hook.when_pressed = self.on_hook    # Circuit closes (hook down)
            else:  # NO
                self.hook.when_released = self.on_hook   # Circuit opens (hook down)
                self.hook.when_pressed = self.off_hook   # Circuit closes (hook up)
        else:
            # Normal behavior
            if pull_up:  # NC
                self.hook.when_pressed = self.off_hook   # Circuit opens (hook up)
                self.hook.when_released = self.on_hook   # Circuit closes (hook down)
            else:  # NO
                self.hook.when_pressed = self.on_hook    # Circuit closes (hook down)
                self.hook.when_released = self.off_hook  # Circuit opens (hook up)

    def setup_rotary(self):
        rotary_gpio = self.config.get("rotary_gpio")
        bounce = self.config.get("rotary_bounce_time", 0.005)

        if not rotary_gpio:
            logger.info("Rotary GPIO not configured. Skipping rotary setup.")
            return

        self.rotary = Button(rotary_gpio, pull_up=True, bounce_time=bounce)
        self.rotary.when_pressed = self.handle_pulse
        
    def handle_pulse(self):
        if self.current_event != CurrentEvent.HOOK:
            logger.info("Ignoring rotary pulse - not in HOOK state.")
            return  # Only count if off-hook
            
        if self.current_digit is None:
            self.current_digit = 0

        self.current_digit += 1

        if self.dial_timer:
            self.dial_timer.cancel()

        self.dial_timer = threading.Timer(self.config.get("dial_timeout", 0.5), self.digit_finished)
        self.dial_timer.start()

    def digit_finished(self):
        if self.current_event != CurrentEvent.HOOK:
            logger.info("Ignoring rotary pulse - not in HOOK state.")
            self.dialed_digits = []
            return 

        digit = self.current_digit
        if digit == 10:
            digit = 0  # 10 pulses = 0
            
        # Normal digit handling
        self.dialed_digits.append(digit)
        self.current_digit = None
        logger.info(f"Digit dialed: {digit}")

        # Handle hotkey directly
        if self.hotkey:
            self.hotkey = False  # Reset hotkey after one use

            if self.dialed_digits == [8, 6]:
                logger.info("Hotkey + 6: Record new greeting.")
                self.read_message("Record new greeting.")
                self.dialed_digits = []
                self.record_new_greeting()
                return

            elif self.dialed_digits == [8, 7]:
                logger.info("Hotkey + 7: Record host message.")
                self.read_message("Record new host message.")
                self.dialed_digits = []
                self.record_new_host_message()
                return

            else:
                logger.info("Hotkey used but invalid digit, ignoring.")
                self.dialed_digits = []
                self.read_message("Invalid hotkey combination.")
                return  # Exit early to avoid falling into normal commands
        
        if len(self.dialed_digits) == 1:
            if self.dialed_digits == [1]:
                logger.info("Dialed 1: Start recording message.")
                self.dialed_digits = []
                self.play_greeting()
                
            elif self.dialed_digits == [2]:
                logger.info("Dialed 2: Play last recorded message.")
                self.dialed_digits = []
                self.play_last_message()
                
            elif self.dialed_digits == [3]:
                logger.info("Dialed 3: Play random message.")
                self.dialed_digits = []
                self.play_random_message()
                
            elif self.dialed_digits == [5]:
                logger.info("Dialed 5: Play random host hessage.")
                self.dialed_digits = []
                self.play_random_host_message()
                
            elif self.dialed_digits == [8]:
                logger.info("Dialed 8: Hotkey button.")
                self.read_message("Hotkey dialled.")
                self.hotkey = True
                
            elif self.dialed_digits == [9]:
                logger.info("Dialed 9: Count messages.")
                self.dialed_digits = []
                                
                count = len(list(Path(self.config["recordings_path"]).glob("*.wav")))
                message = f"There are currently {count} messages recorded."
                self.read_message(message)  
                
            elif self.dialed_digits == [0]:
                logger.info("Dialed 0: Delete last recording.")
                self.dialed_digits = []
                self.delete_last_recording()
                
            else:
                logger.info(f"Unhandled digit(s): {self.dialed_digits}. Resetting.")
                self.read_message("Invalid option.")
                self.dialed_digits = []
        else:
            logger.info(f"Unhandled digit(s): {self.dialed_digits}. Resetting.")
            self.read_message("Invalid option.")
            self.dialed_digits = []
                    
    def off_hook(self):
        """
        Handle off hook event.
        """
        logger.info("Phone off hook.")
        self.current_event = CurrentEvent.HOOK
        
    def on_hook(self):
        """
        Handles the on-hook event to stop and save the recording.
        """
        
        if self.current_event in {CurrentEvent.HOOK, CurrentEvent.RECORDING, CurrentEvent.PLAYBACK}:
            logger.info("Phone on hook. Stopping activity.")
            self.stop_recording_and_playback()
            self.current_event = CurrentEvent.NONE

    def start_recording(self, output_file: str):
        """
        Starts the audio recording process and sets a timer for time exceeded event.
        """
        
        if self.current_event != CurrentEvent.RECORDING:
            logger.warning("Attempted to start recording outside of HOOK state.")
            return

        if self.audio_interface.recording_process is not None:
            logger.warning("Recording is already in progress. Ignoring new recording request.")
            return
            
        self.last_recording_deletable = False

        self.audio_interface.start_recording(output_file)
        logger.info("Recording started...")
        self.current_event = CurrentEvent.RECORDING 
        
        # Store recording information
        self.last_recording_path = output_file
        self.last_recording_deletable = True

        # Start a timer to handle the time exceeded event
        self.timer = threading.Timer(
            self.config["time_exceeded_length"], self.time_exceeded
        )
        self.timer.start()

    def play_greeting(self):
        """
        Plays the greeting and beep sounds, checking for the on-hook event.
        Calls start_recording at end
        """
        self.audio_interface.continue_playback = self.current_event == CurrentEvent.HOOK
        self.current_event = CurrentEvent.RECORDING

        logger.info("Playing greeting")
        self.audio_interface.play_audio(
            self.config["greeting"]       
            )

        # Stop if playback was interrupted
        if self.current_event != CurrentEvent.RECORDING:
            logger.info("Greeting was interrupted. Aborting.")
            return

        # Prepare recording path
        timestamp = datetime.now().isoformat()
        output_file = str(Path(self.config["recordings_path"]) / f"{timestamp}.wav")
        logger.info(f"Will save recording to: {output_file}")

        recordings_path = Path(self.config["recordings_path"])
        logger.info(f"Recording directory exists: {recordings_path.exists()}")
        logger.info(f"Recording directory is writable: {os.access(str(recordings_path), os.W_OK)}")

        # Play beep
        if self.current_event == CurrentEvent.RECORDING:
            logger.info("Playing beep...")
            self.audio_interface.play_audio(
                self.config["beep"]
            )

        # Final check before recording
        if self.current_event == CurrentEvent.RECORDING:
            self.start_recording(output_file)
        else:
            logger.info("Recording was aborted before it could start.")
        
        self.current_event = CurrentEvent.HOOK


    def delete_last_recording(self):
        """
        Delete the last recording
        """
        if not self.last_recording_path:
            logger.info("No recording to delete.")
            message = f"There are no message to delete."
            self.read_message(message)  
            return

        elif not self.last_recording_deletable:
            logger.info("Recording is no longer deletable (a new one has been made).")
            message = f"Could not delete message."
            self.read_message(message)  
            return
        
        else:
            try:
                os.remove(self.last_recording_path)
                logger.info(f"Deleted recent recording: {self.last_recording_path}")
                self.last_recording_path = None
                self.last_recording_deletable = False
                
                message = f"Message deleted."
                self.read_message(message)  
                
            except Exception as e:
                logger.error(f"Failed to delete recording: {e}")
            
            
    def read_message(self, message):
        """Reads a message using pico2wave and aplay. Can be interrupted."""
        self.current_event = CurrentEvent.PLAYBACK
        self.audio_interface.continue_playback = False
        logger.info(f"Speaking message: {message}")

        tts_path = "/tmp/pico_tts.wav"  # ? use a unique temporary file
        
        try:
            subprocess.run(
                ["pico2wave", "-w", tts_path, (f".. {message}")],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )

            time.sleep(0.2)  # give audio device a chance to wake up

            self.tts_process = subprocess.Popen(
                ["aplay", "-D", self.config["alsa_hw_mapping"], tts_path],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )

            while self.tts_process.poll() is None:
                if self.current_event != CurrentEvent.PLAYBACK:
                    self.tts_process.terminate()
                    logger.info("TTS playback interrupted.")
                    break
                time.sleep(0.1)

        except Exception as e:
            logger.error(f"TTS failed: {e}")
        finally:
            self.tts_process = None
            self.current_event = CurrentEvent.HOOK

            # Optional: flush ALSA device with silence
            try:
                subprocess.run(
                    ["aplay", "-D", str(self.audio_interface.alsa_hw_mapping), self.config["silence_path"]],
                    check=True
                )
            except Exception as e:
                logger.warning(f"Failed to play silence after TTS: {e}")


    def time_exceeded(self):
        """
        Handles the event when the recording time exceeds the limit.
        """
        logger.info("Recording time exceeded. Stopping recording.")
        self.audio_interface.stop_recording()
        self.audio_interface.play_audio(
            self.config["time_exceeded"], 
        )
        self.current_event = CurrentEvent.NONE

    def shutdown(self):
        print("System shutting down...")
        os.system("sudo shutdown now")

    def stop_recording_and_playback(self):
        """
        Stop recording and playback processes regardless of states.
        This is called when hanging up.
        """
    
        if hasattr(self, "timer") and self.timer is not None:
            self.timer.cancel()
            self.timer = None

        self.audio_interface.stop_recording()
        self.audio_interface.continue_playback = False
        self.audio_interface.stop_playback()
        
        # Interrupt TTS if speaking
        if self.tts_process and self.tts_process.poll() is None:
            self.tts_process.terminate()
            logger.info("Stopped TTS process.")
            self.tts_process = None

        logger.info("Waiting for actions")

    def play_last_message(self):
        """
        Plays last recorded message.
        """

        path = Path(self.config["recordings_path"])
        wav_files = sorted(path.glob("*.wav"), reverse=True)
        if not wav_files:
            logger.info("No messages found to play.")
            return

        self.current_event = CurrentEvent.PLAYBACK
        self.audio_interface.continue_playback = True 
        
        latest = wav_files[0]
        logger.info(f"Playing last message: {latest}")

        self.audio_interface.play_audio(
            str(latest)
        )
        self.current_event = CurrentEvent.HOOK
        
    def play_random_message(self):
        """
        Plays a random message.
        """

        path = Path(self.config["recordings_path"])
        wav_files = sorted(path.glob("*.wav"))

        if not wav_files:
            logger.info("No messages found to play.")
            return

        self.current_event = CurrentEvent.PLAYBACK
        self.audio_interface.continue_playback = True 

        random_file = random.choice(wav_files)
        logger.info(f"Playing random message: {random_file}")

        self.audio_interface.play_audio(
            str(random_file)
        )

        self.current_event = CurrentEvent.HOOK
        
    def play_random_host_message(self):
        """
        Plays a random greeting.
        """
        gpath = Path(self.config["host_messages_path"])
        wav_files = sorted(gpath.glob("*.wav"))

        if not wav_files:
            logger.info("No ghost messages found to play.")
            return

        self.current_event = CurrentEvent.PLAYBACK
        self.audio_interface.continue_playback = True 

        random_greeting = random.choice(wav_files)
        logger.info(f"Playing random host_message: {random_greeting}")

        self.audio_interface.play_audio(
            str(random_greeting)
        )

        self.current_event = CurrentEvent.HOOK
        
    def record_new_greeting(self):
        """
        Records a new greeting message and replaces the existing 'greeting.wav' file.
        """
        self.audio_interface.continue_playback = self.current_event == CurrentEvent.HOOK

        # Optionally play a beep to indicate recording is about to start
        logger.info("Recording new greeting. Playing beep...")
        self.audio_interface.play_audio(
            self.config["beep"]
        )

        # AFTER beep is played, set event to recording
        self.current_event = CurrentEvent.RECORDING

        # Start recording to the greeting path
        path = str(Path(self.config["greeting"]))
        self.start_recording(path)

        # Note: The recording stops automatically when the user hangs up (on_hook)

    def record_new_host_message(self):
        """
        Records a new host message in /host_messages/.
        """
        self.audio_interface.continue_playback = self.current_event == CurrentEvent.HOOK

        # Optionally play a beep to indicate recording is about to start
        logger.info("Recording new host message. Playing beep...")
        self.audio_interface.play_audio(
            self.config["beep"]
        )

        # AFTER beep is played, set event to recording
        self.current_event = CurrentEvent.RECORDING

        # Start recording to the greeting path
        timestamp = datetime.now().isoformat().replace(":", "-")  # Remove colons for filename safety
        filename = f"{timestamp}.wav"
        path = Path(self.config["host_messages_path"]) / filename
        self.start_recording(str(path))

        # Note: The recording stops automatically when the user hangs up (on_hook)


    def run(self):
        """
        Starts the main event loop waiting for phone hook events.
        """
        logger.info("System ready. Lift the handset to start.")
        pause()


if __name__ == "__main__":
    CONFIG_PATH = Path(__file__).parent / "../config.yaml"
    logger.info(f"Using configuration file: {CONFIG_PATH}")
    guest_book = AudioGuestBook(CONFIG_PATH)
    guest_book.run()
