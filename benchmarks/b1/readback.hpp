#pragma once
namespace b1bench {
fs::path folder;

void save(const char* name, const void* data, size_t size) {
    std::ofstream file(folder / name, std::ios::binary);
    file.write(static_cast<const char*>(data), size);
    file.close();
    check(file.good(), name);
}

void captureState(unsigned frame) {
    folder = out / scene / std::to_string(frame);
    fs::create_directories(folder);
    auto actual = encode(frame, camera, Gravity, objects);
    save("state.bin", actual.data(), actual.size());
}

void readBuffer(GLuint id, int bytes, void* data) {
    glBindBuffer(GL_COPY_READ_BUFFER, id);
    GLint allocated = 0;
    glGetBufferParameteriv(GL_COPY_READ_BUFFER, GL_BUFFER_SIZE, &allocated);
    check(allocated == bytes, "Grid buffer size");
    glGetBufferSubData(GL_COPY_READ_BUFFER, 0, bytes, data);
}

// Bind the actual VAO to inspect attribute 0. COPY_READ never replaces the
// element buffer of a VAO, including on B1 cache hits.
void captureBuffers(const Engine& e) {
    int vao = integer(GL_VERTEX_ARRAY_BINDING);
    int previous = integer(GL_COPY_READ_BUFFER_BINDING);
    glBindVertexArray(e.gridVAO);
    GLint binding, stride, size, type;
    glGetVertexAttribiv(0, GL_VERTEX_ATTRIB_ARRAY_BUFFER_BINDING, &binding);
    glGetVertexAttribiv(0, GL_VERTEX_ATTRIB_ARRAY_STRIDE, &stride);
    glGetVertexAttribiv(0, GL_VERTEX_ATTRIB_ARRAY_SIZE, &size);
    glGetVertexAttribiv(0, GL_VERTEX_ATTRIB_ARRAY_TYPE, &type);
    check(binding == e.gridVBO && stride == sizeof(glm::vec3) && size == 3 && type == GL_FLOAT,
          "Grid vertex layout");
    check(integer(GL_ELEMENT_ARRAY_BUFFER_BINDING) == e.gridEBO && e.gridIndexCount == 2500,
          "Grid EBO");
    std::array<glm::vec3, 676> vertices;
    std::array<GLuint, 2500> indices;
    readBuffer(e.gridVBO, sizeof(vertices), vertices.data());
    readBuffer(e.gridEBO, sizeof(indices), indices.data());
    glBindBuffer(GL_COPY_READ_BUFFER, previous);
    glBindVertexArray(vao);

    std::array<float, 676 * 3> packed;
    for (size_t i = 0; i < vertices.size(); ++i)
        std::memcpy(&packed[3*i], glm::value_ptr(vertices[i]), 3*sizeof(float));
    save("vertices.bin", packed.data(), sizeof(packed));
    save("indices.bin", indices.data(), sizeof(indices));
}

// Only change pack and read state. No program switch or active texture switch
// is needed. glGetTexImage runs AFTER the quad and after the back-buffer read.
void pixels(const Engine& e, bool finalImage) {
    check(integer(GL_READ_FRAMEBUFFER_BINDING) == 0, "Expected default framebuffer");
    int read = integer(GL_READ_BUFFER);
    int pbo = integer(GL_PIXEL_PACK_BUFFER_BINDING);
    int texture = integer(GL_TEXTURE_BINDING_2D);
    int alignment = integer(GL_PACK_ALIGNMENT);
    int length = integer(GL_PACK_ROW_LENGTH);
    int rows = integer(GL_PACK_SKIP_ROWS);
    int columns = integer(GL_PACK_SKIP_PIXELS);
    glReadBuffer(GL_BACK);
    glBindBuffer(GL_PIXEL_PACK_BUFFER, 0);
    glPixelStorei(GL_PACK_ALIGNMENT, 1);
    glPixelStorei(GL_PACK_ROW_LENGTH, 0);
    glPixelStorei(GL_PACK_SKIP_ROWS, 0);
    glPixelStorei(GL_PACK_SKIP_PIXELS, 0);

    std::vector<unsigned char> image(800*600*4);
    glReadPixels(0, 0, 800, 600, GL_RGBA, GL_UNSIGNED_BYTE, image.data());
    save(finalImage ? "final.rgba" : "grid.rgba", image.data(), image.size());
    if (finalImage) {
        glMemoryBarrier(GL_TEXTURE_UPDATE_BARRIER_BIT);
        glBindTexture(GL_TEXTURE_2D, e.texture);
        GLint w, h, format;
        glGetTexLevelParameteriv(GL_TEXTURE_2D, 0, GL_TEXTURE_WIDTH, &w);
        glGetTexLevelParameteriv(GL_TEXTURE_2D, 0, GL_TEXTURE_HEIGHT, &h);
        glGetTexLevelParameteriv(GL_TEXTURE_2D, 0, GL_TEXTURE_INTERNAL_FORMAT, &format);
        check(w == 200 && h == 150 && format == GL_RGBA8, "Compute texture");
        glGetTexImage(GL_TEXTURE_2D, 0, GL_RGBA, GL_UNSIGNED_BYTE, image.data());
        save("compute.rgba", image.data(), 200*150*4);
        glBindTexture(GL_TEXTURE_2D, texture);
    }
    glPixelStorei(GL_PACK_ALIGNMENT, alignment);
    glPixelStorei(GL_PACK_ROW_LENGTH, length);
    glPixelStorei(GL_PACK_SKIP_ROWS, rows);
    glPixelStorei(GL_PACK_SKIP_PIXELS, columns);
    glBindBuffer(GL_PIXEL_PACK_BUFFER, pbo);
    glReadBuffer(read);
}

void captureGrid(const Engine& e) {
    std::array<float, 16> received{};
    glGetUniformfv(e.gridShaderProgram, location, received.data());
    save("sent.bin", sent.data(), sizeof(sent));
    save("uniform.bin", received.data(), sizeof(received));
    if (scene == "diagnostic") pixels(e, false);
}

bool fullFrame(unsigned frame) {
    return scene == "original" || frame == 0 || frame == 2 || frame == 11;
}

void captureOriginal(const Engine& e) {
    pixels(e, true);
}
} // namespace b1bench
