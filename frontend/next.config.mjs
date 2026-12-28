export default { async rewrites() { return [{ source: "/api/:p*", destination: "http://api:8000/api/:p*" }]; } };
