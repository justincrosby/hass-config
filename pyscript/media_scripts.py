# List of all google cast media players
MEDIA_PLAYERS = {
    "media_player.backyard_speaker",
    "media_player.denon_avr_x1300w",
    "media_player.kitchen_speaker",
    "media_player.living_room_audio",
    "media_player.master_bathroom_speaker",
    "media_player.master_bedroom_audio"
}

# Convert from music assistant media player to google cast media player
MEDIA_PLAYER_MASS_TRANSLATION = {
    "media_player.mass_home": "media_player.home_audio",
    "media_player.mass_fake_home": "media_player.fake_home_audio",
    "media_player.mass_master_suite": "media_player.master_suite_audio",
    "media_player.mass_backyard": "media_player.backyard_speaker",
    "media_player.denon_avr_x1300w": "media_player.denon_avr_x1300w",
    "media_player.mass_kitchen": "media_player.kitchen_speaker",
    "media_player.mass_living_room": "media_player.living_room_audio",
    "media_player.mass_master_bathroom": "media_player.master_bathroom_speaker",
    "media_player.mass_master_bedroom": "media_player.master_bedroom_audio"
}

# Default volume levels for media players
MEDIA_PLAYER_DEFAULT_VOLUME = {
    "media_player.backyard_speaker": 0.72,
    "media_player.denon_avr_x1300w": 0.43,
    "media_player.kitchen_speaker": 0.68,
    "media_player.living_room_audio": 0.72,
    "media_player.master_bathroom_speaker": 0.55,
    "media_player.master_bedroom_audio": 0.72
}

# Define speaker groups
MASTER_SUITE_SPEAKERS = [
    "media_player.master_bathroom_speaker",
    "media_player.master_bedroom_audio"
]

HOME_SPEAKERS = [
    "media_player.backyard_speaker",
    "media_player.denon_avr_x1300w",
    "media_player.kitchen_speaker",
    "media_player.living_room_audio",
    "media_player.master_bathroom_speaker",
    "media_player.master_bedroom_audio"
]

FAKE_HOME_SPEAKERS = [
    "media_player.backyard_speaker",
    "media_player.kitchen_speaker",
    "media_player.living_room_audio",
    "media_player.master_bathroom_speaker",
    "media_player.master_bedroom_audio"
]

# Media player groups definition
MEDIA_PLAYER_GROUPS = {
    "media_player.mass_home": HOME_SPEAKERS,
    "media_player.home_audio": HOME_SPEAKERS,
    "media_player.mass_fake_home": FAKE_HOME_SPEAKERS,
    "media_player.fake_home_audio": FAKE_HOME_SPEAKERS,
    "media_player.mass_master_suite": MASTER_SUITE_SPEAKERS,
    "media_player.master_suite_audio": MASTER_SUITE_SPEAKERS
}

DENON = "media_player.denon_avr_x1300w"
START_VOLUME = 0.01


def _resolve_volume_targets(group_name, volume_level=None):
    """Return {speaker_entity: target_volume} for a group or speaker."""
    if group_name in MEDIA_PLAYER_GROUPS:
        entities = MEDIA_PLAYER_GROUPS[group_name]
    elif group_name in MEDIA_PLAYER_MASS_TRANSLATION:
        entities = [MEDIA_PLAYER_MASS_TRANSLATION[group_name]]
    elif group_name in MEDIA_PLAYERS:
        entities = [group_name]
    else:
        log.error(f"Group '{group_name}' not found.")
        return {}

    override = None
    if volume_level is not None:
        try:
            parsed = float(volume_level)
            if parsed > 0:
                override = parsed
        except (TypeError, ValueError):
            pass

    targets = {}
    for entity_id in entities:
        target = override if override is not None else MEDIA_PLAYER_DEFAULT_VOLUME.get(entity_id)
        if target is None:
            log.error(f"No default volume level defined for {entity_id}")
        else:
            targets[entity_id] = target
    return targets


def _set_volume_if_possible(entity_id, volume_level):
    """Set a player's volume if it exists and reports a volume level."""
    player_state = state.get(entity_id)
    if player_state in (None, "unavailable", "unknown"):
        log.warning(f"Skipping volume set for unavailable player {entity_id}")
        return False
    attrs = state.getattr(entity_id) or {}
    if attrs.get("volume_level") is None:
        log.warning(f"No volume_level on {entity_id}, skipping volume set")
        return False
    try:
        media_player.volume_set(entity_id=entity_id, volume_level=volume_level)
        return True
    except Exception as err:
        log.warning(f"Could not set volume on {entity_id}: {err}")
        return False


def _prepare_cast_receiver():
    """Make sure the Denon is on and using the CastAudio input."""
    try:
        if state.get(DENON) != "on":
            media_player.turn_on(entity_id=DENON)
            task.wait_until(state_trigger=f"{DENON} == 'on'", state_hold=1, timeout=5)
        if state.get(DENON) == "on" and (state.getattr(DENON) or {}).get("source") != "CastAudio":
            media_player.select_source(entity_id=DENON, source="CastAudio")
            task.sleep(0.3)
        elif state.get(DENON) != "on":
            log.warning(f"{DENON} did not turn on; skipping receiver input switch")
    except Exception as err:
        log.warning(f"Could not prepare {DENON} for CastAudio: {err}")


def _to_seconds(value, default=20):
    """Coerce a service argument to a positive number of seconds."""
    try:
        seconds = float(value)
        return seconds if seconds > 0 else default
    except (TypeError, ValueError):
        return default


def _fade_targets(targets, duration):
    """Start a concurrent gradual-volume fade for each target speaker."""
    duration = _to_seconds(duration)
    for entity_id, target_volume in targets.items():
        # pyscript passes keyword args directly as service data (no data=/target= wrapper)
        grad_vol.set_volume(
            entity_id=[entity_id],
            volume=target_volume,
            duration=duration,
        )
        log.info(f"Fading {entity_id} to {target_volume} over {duration}s")


@service
def set_default_audio_levels(group_name="", duration=10):
    """Fade all media players in the specified group to their default volume levels."""
    targets = _resolve_volume_targets(group_name)
    if not targets:
        return
    if DENON in targets:
        _prepare_cast_receiver()
    _fade_targets(targets, _to_seconds(duration, 10))


@service
def switch_to_shield():
    """yaml
name: Switch to Shield
description: Turns on the receiver, resets the volume to a known level, and switches to Shield input
"""
    if state.get(DENON) != "on":
        media_player.turn_on(entity_id=DENON)
        task.wait_until(state_trigger=f"{DENON} == 'on'", state_hold=2, timeout=15)
        media_player.volume_set(entity_id=DENON, volume_level=0.55)
    media_player.select_source(entity_id=DENON, source="Shield")


@service
def start_playlist(entity_id="", playlist_uri="", volume_level=None, duration=20):
    """yaml
name: Start Playlist
description: Starts a playlist and smoothly fades each speaker up to its default volume (or an optional override)
fields:
  entity_id:
    description: the music assistant or cast media player entity
    example: media_player.mass_home
    required: true
  playlist_uri:
    description: the URI of the playlist to play
    example: spotify:playlist:37i9dQZF1DXcBWIGoYBM5M
    required: true
  volume_level:
    description: optional target volume override (0.0 to 1.0); leave unset/0 to use each speaker's default
    example: 0.35
  duration:
    description: duration in seconds for the fade-in
    example: 20
    required: false
"""
    targets = _resolve_volume_targets(entity_id, volume_level)
    if not targets:
        log.error(f"Not starting playlist: no volume targets for {entity_id}")
        return
    duration = _to_seconds(duration, 20)

    if DENON in targets:
        _prepare_cast_receiver()

    # Drop every speaker to near-silent before playback starts
    for speaker in targets:
        _set_volume_if_possible(speaker, START_VOLUME)
    if entity_id not in targets:
        _set_volume_if_possible(entity_id, START_VOLUME)
    task.sleep(0.5)

    media_player.shuffle_set(entity_id=entity_id, shuffle=True)
    music_assistant.play_media(media_id=playlist_uri, enqueue="replace", entity_id=entity_id)
    try:
        task.wait_until(
            state_trigger=f"{entity_id} == 'playing'",
            timeout=15,
        )
    except Exception as err:
        log.warning(f"Timed out waiting for {entity_id} to start playing: {err}")
    if state.get(entity_id) != "playing":
        log.warning(f"{entity_id} is still '{state.get(entity_id)}' after play_media")

    # Some Cast/Music Assistant players ignore or overwrite volume_set while idle,
    # so once playback is actually active, re-assert the low start volume before fading.
    for speaker in targets:
        _set_volume_if_possible(speaker, START_VOLUME)
    if entity_id not in targets:
        _set_volume_if_possible(entity_id, START_VOLUME)
    task.sleep(0.5)

    # Fade each physical speaker to its own target volume at the same time
    _fade_targets(targets, duration)


@service
def fade_out_playlist(entity_id="", duration=20):
    """yaml
name: Fade Out Playlist
description: Fades the selected speakers down to near-silent over the given duration
fields:
  entity_id:
    description: the music assistant or cast media player entity
    example: media_player.mass_home
    required: true
  duration:
    description: duration in seconds for the fade-out
    example: 20
    required: false
"""
    duration = _to_seconds(duration, 20)
    targets = _resolve_volume_targets(entity_id)
    if not targets:
        targets = {entity_id: START_VOLUME}
    _fade_targets(targets, duration)
    if entity_id:
        _set_volume_if_possible(entity_id, START_VOLUME)
