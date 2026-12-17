const upstream=process.env.DOC_API_ORIGIN || 'http://127.0.0.1:8783';
export default {
  output: 'standalone',
  poweredByHeader: false,
  experimental: { proxyClientMaxBodySize: '161mb' },
  async rewrites(){return process.env.NEXT_PUBLIC_DOC_UPLOAD_PROFILE==='vercel'?[]:[{source:'/api/:slug*',destination:upstream+'/:slug*'}]},
  async headers(){return [{source:'/:path*',headers:[
    {key:'Referrer-Policy',value:'no-referrer'},
    {key:'X-Content-Type-Options',value:'nosniff'},
    {key:'X-Frame-Options',value:'DENY'},
    {key:'Content-Security-Policy',value:"base-uri 'none'; form-action 'self'; frame-ancestors 'none'; object-src 'none'; connect-src 'self'"}
  ]}]}
};
