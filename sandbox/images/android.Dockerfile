# The Sandbox's Android image: the universal image plus Android's build tools and its emulator, so a sandboxed folder
# (every user's folder) can build Android apps and try them in an emulator of its own, inside the folder's container.
# There the app's 10.0.2.2 is the container itself, not Studio's machine.
#
# Built by Studio from what Tools & setup → Android apps and emulator installed (each file checked against its pinned
# sha256 there), so building it downloads nothing: Studio hard-links the JDK, Gradle, the SDK and Gradle's dependency
# cache from that folder (~/.local/opt/android) into a build folder with studio-avd (`build_android_image`). The Gradle dependencies the
# host has already fetched come along as a read-only cache (GRADLE_RO_DEP_CACHE), so a usual app builds with the
# folder's internet off too. The container needs /dev/kvm (Studio passes it only to containers of this image).
ARG BASE=strata-sandbox:universal
FROM ${BASE}
ARG GRADLE=gradle-9.9.4
ARG SANDBOX_UID=1000
ARG SANDBOX_GID=1000

# What the emulator's programs load (it runs without a window, but links Qt, X11 and PulseAudio all the same).
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      libpulse0 libnss3 libnspr4 libxcomposite1 libxcursor1 libxdamage1 libxi6 libxtst6 libxrandr2 libxkbfile1 \
      libx11-xcb1 libxkbcommon0 libxkbcommon-x11-0 libgl1 libegl1 libglib2.0-0t64 libdbus-1-3 libfontconfig1 \
      libasound2t64 libbsd0 libdrm2 libgbm1 libc++1 \
 && rm -rf /var/lib/apt/lists/*

COPY --chown=${SANDBOX_UID}:${SANDBOX_GID} jdk /opt/android/jdk
COPY --chown=${SANDBOX_UID}:${SANDBOX_GID} ${GRADLE} /opt/android/gradle
COPY --chown=${SANDBOX_UID}:${SANDBOX_GID} sdk /opt/android/sdk
COPY --chown=${SANDBOX_UID}:${SANDBOX_GID} modules-2 /opt/android/gradle-ro/modules-2
COPY studio-avd /opt/android/bin/studio-avd

ENV ANDROID_HOME=/opt/android/sdk \
    ANDROID_SDK_ROOT=/opt/android/sdk \
    JAVA_HOME=/opt/android/jdk \
    GRADLE_RO_DEP_CACHE=/opt/android/gradle-ro \
    ANDROID_USER_HOME=/home/sandbox/.android \
    ANDROID_AVD_HOME=/home/sandbox/.android/avd \
    PATH=/opt/android/bin:/opt/android/jdk/bin:/opt/android/gradle/bin:/opt/android/sdk/platform-tools:/opt/android/sdk/emulator:/opt/android/sdk/cmdline-tools/latest/bin:$PATH

# The files belong to the sandbox's user (the account Studio runs as), as they did on this machine: Tools & setup's
# programs are executable by their owner only, and a chmod -R would copy all 6 GB into another layer.
RUN chmod 755 /opt/android/bin/studio-avd \
 && echo 'export ANDROID_HOME=/opt/android/sdk ANDROID_SDK_ROOT=/opt/android/sdk JAVA_HOME=/opt/android/jdk GRADLE_RO_DEP_CACHE=/opt/android/gradle-ro ANDROID_USER_HOME=$HOME/.android ANDROID_AVD_HOME=$HOME/.android/avd PATH=/opt/android/bin:/opt/android/jdk/bin:/opt/android/gradle/bin:/opt/android/sdk/platform-tools:/opt/android/sdk/emulator:/opt/android/sdk/cmdline-tools/latest/bin:$PATH' > /etc/profile.d/strata-android.sh

LABEL studio.android="1"
