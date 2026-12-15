// @ts-check

/** @type {import('@docusaurus/plugin-content-docs').SidebarsConfig} */
const sidebars = {
  ptf: [
    {type: 'doc', id: 'README', label: 'Overview'},
    {type: 'doc', id: 'core', label: 'Core specification'},
    {type: 'doc', id: 'services', label: 'Services'},
    {
      type: 'category',
      label: 'Modules',
      collapsed: false,
      items: [
        {type: 'doc', id: 'modules/delegation', label: 'Delegation'},
        {type: 'doc', id: 'modules/access-authorization', label: 'Access authorization'},
      ],
    },
    {type: 'doc', id: 'schemas/README', label: 'Credential schemas'},
    {
      type: 'category',
      label: 'Profiles',
      collapsed: false,
      items: [
        {
          type: 'category',
          label: 'CEADS',
          link: {type: 'doc', id: 'profiles/ceads'},
          collapsed: false,
          items: [{type: 'doc', id: 'profiles/ceads/framework', label: 'Complete framework'}],
        },
        {type: 'doc', id: 'profiles/template', label: 'Template'},
      ],
    },
  ],
};

module.exports = sidebars;
