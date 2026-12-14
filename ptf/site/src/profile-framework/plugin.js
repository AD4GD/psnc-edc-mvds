const {FRAMEWORK_PAGE} = require('../spec-files');

// "pre" so the loader runs before the docs plugin's Markdown loader.
module.exports = function profileFrameworkPlugin() {
  return {
    name: 'ptf-profile-framework',
    configureWebpack() {
      return {
        module: {
          rules: [{test: FRAMEWORK_PAGE, enforce: 'pre', use: [require.resolve('./loader')]}],
        },
      };
    },
  };
};
