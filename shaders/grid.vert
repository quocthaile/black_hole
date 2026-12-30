#version 330 core

// Attribute 0 holds the cached grid vertices in world-space meters.
layout(location = 0) in vec3 aPos;
uniform mat4 viewProj; // Updated on every draw, even when the mesh is reused.

void main()
{
    gl_Position = viewProj * vec4(aPos, 1.0);
}
