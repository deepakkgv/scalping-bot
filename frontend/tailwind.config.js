/** @type {import('tailwindcss').Config} */
export default {
    content: [
        "./index.html",
        "./src/**/*.{js,ts,jsx,tsx}",
    ],
    darkMode: 'class',
    theme: {
        extend: {
            colors: {
                dark: {
                    primary: '#0a0a0f',
                    secondary: '#12121a',
                    tertiary: '#1a1a24',
                    border: '#2a2a3a',
                },
                accent: {
                    green: '#00ff88',
                    red: '#ff3366',
                    blue: '#00a8ff',
                    purple: '#9b59f6',
                    gold: '#ffc107',
                }
            },
            backgroundImage: {
                'gradient-radial': 'radial-gradient(var(--tw-gradient-stops))',
                'gradient-glow': 'linear-gradient(135deg, rgba(0, 255, 136, 0.1) 0%, rgba(155, 89, 246, 0.1) 100%)',
            },
            boxShadow: {
                'glow-green': '0 0 30px rgba(0, 255, 136, 0.2)',
                'glow-red': '0 0 30px rgba(255, 51, 102, 0.2)',
                'glow-purple': '0 0 30px rgba(155, 89, 246, 0.2)',
            },
            animation: {
                'pulse-slow': 'pulse 3s cubic-bezier(0.4, 0, 0.6, 1) infinite',
                'blink': 'blink 0.5s ease-in-out',
                'float': 'float 6s ease-in-out infinite',
            },
            keyframes: {
                blink: {
                    '0%, 100%': { opacity: '1' },
                    '50%': { opacity: '0.5' },
                },
                float: {
                    '0%, 100%': { transform: 'translateY(0px)' },
                    '50%': { transform: 'translateY(-10px)' },
                }
            }
        },
    },
    plugins: [],
}
