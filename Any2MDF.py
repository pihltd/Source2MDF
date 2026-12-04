# In theory the generic spreadsheet to MDF generator
import pandas as pd
#from crdclib import crdclib
import argparse
from bento_meta.model import Model, Term, Property
import numpy as np
import src.nodeParser
import math
import glob
import bento_mdf
import logging
import time
from datetime import datetime
import os
from requests.adapters import HTTPAdapter
from urllib3.util import Retry
import json
import requests

from alive_progress import alive_bar

import warnings
warnings.filterwarnings("ignore")

import sys
sys.path.append('../')
from CRDCLib.src.crdclib import crdclib



def stringCleaning(inputstring):
    # Trim leading and trailing whitespaces
    inputstring = inputstring.strip()
    #Replace any spaces with underscore
    inputstring = inputstring.replace(" ", "_")
    #Replace any dashes with underscore
    inputstring = inputstring.replace("-", "_")
    
    return inputstring



def mdfBuildProperty(node, prop_info, datatype='string', verbose=0):
    dataTypeTranslation = {
        'CHARACTER': 'string',
        'ALPHANUMERIC': 'string',
        'NUMBER': 'float',
        'DATE': 'date',
        'Integer': 'integer',
        'Numeric Alpha DVG': 'string'
    }
    if datatype in dataTypeTranslation.keys():
        datatype = dataTypeTranslation[datatype]
    propname = stringCleaning(prop_info['prop'])
    
    propdict = {'handle': propname,
                "_parent_handle": node,
                'is_required': prop_info['isreq'],
                'value_domain': datatype,
                'desc': prop_info['desc'],
                }
    if prop_info['prop'] == 'nan':
        print(f"Nan Prop {propdict}")
    if 'iskey' in prop_info:
        propdict['is_key'] = prop_info['iskey']
    if verbose >= 2:
        print(f"In mdfBuildProp returning the property of\n{propdict}")
    propobj = Property(propdict)
    return propobj


def mdfBuildTerm(handle, row, origin, logger, cde=True, verbose=0):
    #enum = False
    #datatype = None
    if origin not in ['caDSR', 'EDP']:
        return None
    if row['cde_id'] == 0:
        #return None, enum, datatype
        return None
    else:
        if math.isnan(row['cde_version']):
            cdeversion = None
        else:
            cdeversion = row['cde_version']
        logger.info(f"Getting CDE Infor for ID {row['cde_id']} and version {cdeversion}")
        #cdeinfo = crdclib.getCDEInfo(cdeid=row['cde_id'], version=cdeversion)
        cdeinfo = crdclib.getCDEInfo(cdeid=row['cde_id'], logger=logger, version=cdeversion)
        if cdeinfo['cdever']:
            version = str(cdeinfo['cdever'])
        else:
            version = cdeinfo['cdever']
        
        if cde:
            terminfo = {'handle': handle, 'value': cdeinfo['cdename'], 'origin_version': version, 'origin_name': origin, 'origin_id': str(row['cde_id']), 'origin_definition': cdeinfo['cdedef']}
        else:
            terminfo = {'handle': handle, 'value': cdeinfo['cdename'], 'origin_version': version, 'origin_name': origin, 'origin_id': str(row['cde_id'])}
        
        return terminfo
       

def buildPropList(node, startinginfo, mappings, verbose=0):
    proplist = []
    propinfo = mappings['properties']
    node_df = startinginfo[node]
    #
    #  Set the negative defaults for the values so I'm not doing a ton if if/else
    #
    isreq = 'No'
    iskey = 'No'
    property_type = None
    description = None
    for index, row in node_df.iterrows():
        property_name = row['property_name'].strip()
        if propinfo['property_req'] != 'None':
            if type(row['property_req']) is not np.float64:
                isreq = src.nodeParser.isReqParse(row['property_req'].strip())

        if propinfo['property_key'] != 'None':
            if type(row['property_key']) is not float:
                iskey = src.nodeParser.isKeyParse(row['property_key'].strip())

        if propinfo['property_type'] != 'None':
            if type(row['property_type']) is not float:
                property_type = row['property_type'].strip()

        if propinfo['property_description'] != 'None':
            if type(row['property_description']) is not float:
                description = row['property_description'].strip()

        proplist.append({'prop': property_name, 'isreq': isreq, 'iskey': iskey, 'val': property_type, 'desc': description})
    if verbose >= 2:
        print(f"Returning propertylist:\n{proplist}")
    return proplist



def main(args):
    
    #########################################################
    #                                                       #
    #                  Read configs                         #
    #                                                       #
    #########################################################
    
    
    
    if args.verbose >= 1:
        print(f"Reading configuration file {args.configfile}")
    configs = crdclib.readYAML(args.configfile)
    mappings = configs['mappings']
    nodelist = []

    
    #########################################################
    #                                                       #
    #                  Logging                              #
    #                                                       #
    #########################################################
    TIMESTAMP_FORMAT = '%Y-%m-%dT%H%M%S'
    timestamp = datetime.now().strftime(TIMESTAMP_FORMAT)
  
    logname = f"{configs['model_info']['handle']}"
    LOG_PREFIX = f"{logname}_MDF"
    FILE_HANDLER = f"{logname}_MDF"
    logger = logging.getLogger(logname)
    logger.setLevel(logging.DEBUG)
    
    formatter = logging.Formatter(f'<14>1 %(asctime)s.%(msecs)03dZ - {logname} %(process)d - - %(levelname)s: (%(name)s) %(message)s',"%Y-%m-%dT%H:%M:%S")
    formatter.converter = time.gmtime
    
    #File log handler
    log_folder = os.environ.get('BENTO_LOG_FOLDER', 'tmp')
    if not os.path.isdir(log_folder):
        os.makedirs(log_folder, exist_ok=True)
    log_file_prefix = os.environ.get(LOG_PREFIX, 'any2mdf')
    log_file = os.path.join(log_folder, f'{log_file_prefix}-{timestamp}.log')
    
    file_handler = logging.FileHandler(log_file)
    file_handler.name = FILE_HANDLER
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    

    #########################################################
    #                                                       #
    #                  prep work                            #
    #                                                       #
    #########################################################

    if args.verbose >= 1:
        print("Creating an empty MDF object")
    mdf = Model(handle=configs['model_info']['handle'], version=configs['model_info']['version'])

    if configs['source_sheet_type'] == 'xlsx':
        xlfile = pd.ExcelFile(configs['source_sheet_file'])
        sheetlist = xlfile.sheet_names
        for sheet in mappings['excluded_tabs']:
            sheetlist.remove(sheet)

    #########################################################
    #                                                       #
    #                  Nodes                                #
    #                                                       #
    #########################################################
        if args.verbose >= 1:
            print("Adding Nodes")
    
        nodelist = src.nodeParser.xlNodeParse(sheetlist=sheetlist, mappings=mappings, xlfile=xlfile)
        nodelist = [stringCleaning(x) for x in nodelist]
        nodedict = {}
        for node in nodelist:
            nodedict[node.lower()] = node
        nodelist = [x.lower() for x in nodelist]
        
   
        if args.verbose >= 2:
            print(f"Returned nodelist: {nodelist}")
            print(f"Nodedict: {nodedict}")
        mdf = crdclib.mdfAddNodes(mdfmodel=mdf, nodelist=nodelist)
        if args.verbose >= 2:
            print(f"Model nodes: {mdf.nodes.keys()}")
        
    elif configs['source_sheet_type'] == 'csv':
        nodelist = src.nodeParser.csvNodeParse(configs=configs)
        nodelist = [x.lower() for x in nodelist]

    #########################################################
    #                                                       #
    #                   Startign Dataframe                  #
    #                                                       #
    #########################################################
    if args.verbose >= 1:
        print("Creating staring dataframes")

    if configs['source_sheet_type'] == 'xlsx':
        temp_starting_info, nodelist = src.nodeParser.xlDataFramer(nodedict=nodedict, xlfile=xlfile, mappings=mappings, sheetlist=sheetlist)
        starting_info = {}
        for node, df in temp_starting_info.items():
            starting_info[node] = src.nodeParser.dfColumnRenamer(df=df, mappings=mappings)
        
        if args.verbose >= 2:
            for node, df in starting_info.items():
                print(f"Node: {node}\nDataframe:\n{df}\n\n")
    
    # Clean out any entries where the property is missing:
    for node, temp_df in starting_info.items():
        temp_df = temp_df[temp_df['property_name'].notna()]  
        starting_info[node] = temp_df

        # For QA purposes Only
        #temp_df = starting_info['Program']
        #starting_info = {}
        #starting_info['Program'] = temp_df


    #########################################################
    #                                                       #
    #                  Properties Part Deux                 #
    #                                                       #
    #########################################################
    
    if args.verbose >= 1:
            print("Adding properties to nodes")
    if args.verbose >= 2:
            print(f"Starting Info Keys:  {list(starting_info.keys())}")
            

    with alive_bar(len(starting_info.keys())) as nodebar:
        for node in starting_info.keys():
            proplist = buildPropList(node=node, startinginfo=starting_info, mappings=mappings, verbose=args.verbose)
            for prop in proplist:
                #TODO: Check to see if prop['prop'] is 'nan' and throw away if it is.  Solves a problem in the SDM model
                if prop['prop'] != 'nan':
                    node_df = starting_info[node]
                    prop_df = node_df.loc[node_df['property_name'] == prop['prop']]
                    row = prop_df.iloc[0]
                    if type(row['cde_id']) in [int, np.int64]:
                        #TODO Need to re-do this part so caDSR isn't being called twice for every CDE.
                        terminfo = mdfBuildTerm(handle=prop['prop'], row=row, origin='caDSR', cde=True, logger=logger, verbose=args.verbose)
                        logger.info(f"Handle: {prop['prop']}  Terminfo: {terminfo}")
                        if terminfo is not None:
                            termobj = Term(terminfo)
                            if 'origin_definition' in terminfo.keys():
                                del terminfo['origin_definition']
                                logger.info(f"Handle: {prop['prop']}   EDPInfo: {terminfo}")
                                edpobj = Term(terminfo)
                            else:
                                logger.info(f"Handle: {prop['prop']}   EDPInfo: {terminfo}")
                                edpobj = Term(terminfo)
                    # Now build the property
                    propobj = mdfBuildProperty(node=node, prop_info=prop, verbose=args.verbose)
                    # Add the prop to the model
                    nodeobj = mdf.nodes[node]
                    mdf.add_prop(nodeobj, propobj)
                    # Add terms and EDPs if they exist
                    if terminfo is not None:
                        mdf.annotate(propobj, termobj)
                        if configs['edp_enums']:
                            if propobj.value_domain != 'value_set':
                                propobj.value_domain = 'value_set'
                            mdf.add_edp_term(propobj, edpobj)
            nodebar()
                



    #########################################################
    #                                                       #
    #                  Edges                                #
    #                                                       #
    #########################################################
    # Relationships need to be in a separate tab (xlsx) or separate fils (csv)
    if args.verbose >= 1:
        print("Adding relationships")

    # {'handle': A name forthe edge, 'multiplicity': one-to-one, many-to-one, ect, 'src': the name of the source node, 'dst': the name of the destination node, 'desc': a description of the edge}
    edgeinfo = mappings['edge_info']
    if configs['source_sheet_type'] == 'xlsx':
        edge_df = pd.read_excel(xlfile, edgeinfo['edge_info_source'])
        dstnodes = edge_df[edgeinfo['edge_dst']].unique().tolist()
        if args.verbose >= 2:
            print(f"DST node list: {dstnodes}")
        for dstnode in dstnodes:
            edgelist = []
            dst_df = edge_df[edge_df[edgeinfo['edge_dst']] == dstnode]
            for index, row in dst_df.iterrows():
                handle = f"of_{dstnode}".lower()
                dstnode = dstnode.lower()
                card = row[edgeinfo['edge_card']].lower()
                srcnode = row[edgeinfo['edge_src']].lower()
                desc = "TBD"
                edgelist.append({'handle': handle, 'multiplicity': card, 'src': srcnode, 'dst': dstnode, 'desc': desc})
            logger.info(f"Edge list: {edgelist}")
            mdf = crdclib.mdfAddEdges(mdfmodel=mdf, edgelist=edgelist)


    #########################################################
    #                                                       #
    #                  Tags                                 #quite
    #                                                       #
    #########################################################
    if args.verbose >= 1:
        print('Adding tags')
    #Scenario 1 (SDM Case), tags are in spreadsheet
    if 'taginfo' in configs:
        taginfo = configs['taginfo']
        mdf = src.nodeParser.xlTagIt(starting_info=starting_info, taginfo=taginfo, tagtag='nodetags', tagentity='node', mdf=mdf)
        if len(taginfo['propertytags']) >= 1:
            mdf = src.nodeParser.xlTagIt(starting_info=starting_info, taginfo=taginfo, tagtag='propertytags', tagentity='property', mdf=mdf)
    #Scenario 2 (NCIISM case) tags are hand coded in configs.
    elif 'tags' in configs:
        mdf = src.nodeParser.addStaticTags(mdf=mdf, taglist=configs['tags'],verbose=args.verbose)


    #########################################################
    #                                                       #
    #                  Printing                             #
    #                                                       #
    #########################################################
    
    if args.verbose >= 1:
        print(f"Writing files to {configs['output_file_directory']}")
    if 'fileprinting' in configs.keys():
        crdclib.mdfWriteModelFiles(mdf=mdf, sectionlist=configs['fileprinting']['secctionlist'], writedir=configs['output_file_directory'], filenamedict=configs['fileprinting'])
    else:
        crdclib.mdfWriteModelFiles(mdf=mdf, sectionlist=['Model', 'PropDefinitions', 'Terms'], writedir=configs['output_file_directory'])
    
    #########################################################
    #                                                       #
    #                  Load Sheets                          #
    #                                                       #
    #########################################################    
    
    if 'loadsheets' in configs.keys():
        if configs['loadsheets']['create']:
            loadsheets = crdclib.mdfBuildLoadSheets(mdf=mdf, typecolumn=True)
            for node, loadsheet_df in loadsheets.items():
                filename = f"{configs['loadsheets']['loadsheet_dir']}{node}_{mdf.handle}_{mdf.version}.tsv"
                loadsheet_df.to_csv(filename, sep="\t", index=False)
                  
    
    #########################################################
    #                                                       #
    #                  Validation                           #
    #                                                       #
    #########################################################
    
    if configs['validate']:
        if args.verbose >= 1:
            print(f"Validating model from {configs['output_file_directory']}")
        
        #TODO: This is just brute forcing a directory.  Fine for now, but should specify files
        filelist = []
        for file in glob.glob(configs['output_file_directory'] + '*.yml'):
            filelist.append(file)
        
        testmdf = bento_mdf.MDF(*filelist)
        val = bento_mdf.MDFDataValidator(testmdf)
        print(val)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("-c", "--configfile", required=True,  help="Configuration file containing all the input info")
    parser.add_argument('-v', '--verbose', action='count', default=0, help=("Verbosity: -v main section -vv subroutine messages -vvv data returned shown"))

    args = parser.parse_args()

    main(args)
    
    
    


