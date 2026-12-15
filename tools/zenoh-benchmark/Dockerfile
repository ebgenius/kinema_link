ARG ROS_IMAGE=osrf/ros:lyrical-desktop-full
FROM ${ROS_IMAGE}

RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    ros-${ROS_DISTRO}-rmw-zenoh-cpp ros-${ROS_DISTRO}-robot-state-publisher \
    ros-${ROS_DISTRO}-rviz2 ros-${ROS_DISTRO}-xacro \
    curl libgl1-mesa-dri python3-venv xvfb x11vnc openbox novnc websockify \
    && rm -rf /var/lib/apt/lists/*
RUN python3 -m venv --system-site-packages /opt/link \
    && /opt/link/bin/pip install --no-cache-dir eclipse-zenoh==1.10.2

COPY probe.py relay.py viewer.sh /benchmark/
