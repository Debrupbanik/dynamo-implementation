"use client";

import React, { useEffect, useRef } from "react";

const VERTEX_SHADER_SRC = `
  attribute vec2 position;
  void main() {
    gl_Position = vec4(position, 0.0, 1.0);
  }
`;

const FRAGMENT_SHADER_SRC = `
  precision mediump float;
  uniform float u_time;
  uniform vec2 u_resolution;

  // Simple pseudo-random hash
  float hash(vec2 p) {
    return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123);
  }

  // 2D Noise
  float noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    return mix(
      mix(hash(i + vec2(0.0, 0.0)), hash(i + vec2(1.0, 0.0)), u.x),
      mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), u.x),
      u.y
    );
  }

  // Fractal Brownian Motion (FBM)
  float fbm(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    vec2 shift = vec2(100.0);
    mat2 rot = mat2(cos(0.5), sin(0.5), -sin(0.5), cos(0.5));
    for (int i = 0; i < 4; ++i) {
      v += a * noise(p);
      p = rot * p * 2.0 + shift;
      a *= 0.5;
    }
    return v;
  }

  void main() {
    // Normalized coordinates
    vec2 uv = gl_FragCoord.xy / u_resolution.xy;
    
    // Wave motion over time
    float t = u_time * 0.08;
    
    // Coordinate warping (domain warping)
    vec2 q = vec2(0.0);
    q.x = fbm(uv * 1.5 + vec2(t * 1.2, t * 0.8));
    q.y = fbm(uv * 1.5 + vec2(t * 0.5, t * 1.5));
    
    vec2 r = vec2(0.0);
    r.x = fbm(uv * 1.2 + 4.0 * q + vec2(2.8, 9.1) + vec2(t * 0.7));
    r.y = fbm(uv * 1.2 + 4.0 * q + vec2(8.3, 2.4) + vec2(t * 0.5));
    
    float f = fbm(uv * 1.2 + 4.0 * r);
    f = clamp(f, 0.0, 1.0);
    
    // Colors from the prompt:
    // Color 1: #606080 -> rgb(96, 96, 128) -> vec3(0.376, 0.376, 0.502)
    // Color 2: #8d7dca -> rgb(141, 125, 202) -> vec3(0.553, 0.490, 0.792)
    // Color 3: #212121 -> rgb(33, 33, 33) -> vec3(0.129, 0.129, 0.129)
    vec3 c1 = vec3(0.376, 0.376, 0.502);
    vec3 c2 = vec3(0.553, 0.490, 0.792);
    vec3 c3 = vec3(0.129, 0.129, 0.129);
    
    // Mix the base background (c3) with slate blue (c1)
    vec3 col = mix(c3, c1, f);
    
    // Overlay the glowing pastel purple (c2)
    col = mix(col, c2, q.x * 0.85);
    
    // Add fine visual grain/noise for texture
    float grain = (hash(gl_FragCoord.xy + vec2(fract(u_time * 0.01))) - 0.5) * 0.025;
    col += vec3(grain);
    
    // Contrast boost
    col = smoothstep(-0.05, 1.05, col);
    
    gl_FragColor = vec4(col, 1.0);
  }
`;

export default function ShaderGradientBackground() {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const gl = canvas.getContext("webgl");
    if (!gl) {
      console.error("WebGL not supported");
      return;
    }

    // Helper: Compile shader
    const compileShader = (src: string, type: number): WebGLShader | null => {
      const shader = gl.createShader(type);
      if (!shader) return null;
      gl.shaderSource(shader, src);
      gl.compileShader(shader);
      if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
        console.error("Shader compile error:", gl.getShaderInfoLog(shader));
        gl.deleteShader(shader);
        return null;
      }
      return shader;
    };

    const vs = compileShader(VERTEX_SHADER_SRC, gl.VERTEX_SHADER);
    const fs = compileShader(FRAGMENT_SHADER_SRC, gl.FRAGMENT_SHADER);
    if (!vs || !fs) return;

    // Create & link program
    const program = gl.createProgram();
    if (!program) return;
    gl.attachShader(program, vs);
    gl.attachShader(program, fs);
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
      console.error("Program link error:", gl.getProgramInfoLog(program));
      return;
    }
    gl.useProgram(program);

    // Quad geometry (2 triangles covering viewport)
    const vertices = new Float32Array([
      -1, -1,
       1, -1,
      -1,  1,
      -1,  1,
       1, -1,
       1,  1,
    ]);

    const buffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, vertices, gl.STATIC_DRAW);

    const positionLoc = gl.getAttribLocation(program, "position");
    gl.enableVertexAttribArray(positionLoc);
    gl.vertexAttribPointer(positionLoc, 2, gl.FLOAT, false, 0, 0);

    const timeLoc = gl.getUniformLocation(program, "u_time");
    const resolutionLoc = gl.getUniformLocation(program, "u_resolution");

    let animationFrameId: number;
    const startTime = performance.now();

    const resizeCanvas = () => {
      const displayWidth = window.innerWidth;
      const displayHeight = window.innerHeight;
      if (canvas.width !== displayWidth || canvas.height !== displayHeight) {
        canvas.width = displayWidth;
        canvas.height = displayHeight;
        gl.viewport(0, 0, displayWidth, displayHeight);
      }
    };

    window.addEventListener("resize", resizeCanvas);
    resizeCanvas();

    const render = () => {
      const elapsedSeconds = (performance.now() - startTime) / 1000.0;
      
      gl.uniform1f(timeLoc, elapsedSeconds);
      gl.uniform2f(resolutionLoc, canvas.width, canvas.height);
      
      gl.drawArrays(gl.TRIANGLES, 0, 6);
      animationFrameId = requestAnimationFrame(render);
    };

    render();

    // Cleanup
    return () => {
      cancelAnimationFrame(animationFrameId);
      window.removeEventListener("resize", resizeCanvas);
      gl.deleteBuffer(buffer);
      gl.deleteShader(vs);
      gl.deleteShader(fs);
      gl.deleteProgram(program);
    };
  }, []);

  return (
    <canvas
      ref={canvasRef}
      style={{
        position: "fixed",
        top: 0,
        left: 0,
        width: "100vw",
        height: "100vh",
        zIndex: -1,
        pointerEvents: "none",
        display: "block",
        backgroundColor: "#111116",
      }}
    />
  );
}
