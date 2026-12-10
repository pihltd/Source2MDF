import pandas as pd
import sys
#from crdclib import crdclib
import numpy as np
import logging

import sys
sys.path.append('../')
from CRDCLib.src.crdclib import crdclib

def trimList(inputlist):
    outputlist = []
    for entry in inputlist:
        if ";" in entry:
            entry = entry.split(";")[0]
        elif ":" in entry:
            entry = entry.split(":")[0]
        if entry not in outputlist:
            outputlist.append(entry.strip())
    return outputlist



def dfColumnRenamer(df, mappings):
    # Rather than muck about with individual column names, rename them to simple names
    changedict = {}
    for key, info in mappings.items():
        if key == 'node':
            if mappings['nodes'] != 'tab':
                changedict[info] = key
        elif key == 'properties':
            for new, old in mappings['properties'].items():
                if mappings['properties'][new] != 'None':
                    changedict[old] = new
        elif key == 'edge_info':
            for new,old in mappings['edge_info'].items():
                if mappings['edge_info'][new] != 'None':
                    changedict[old] = new
    df.rename(columns=changedict, inplace=True)
    
    for index, row in df.iterrows():
        if row['cde_id'] == 'TBD':
            df.at[index, 'cde_id'] = None
        
    
    #Now cast some columns to known datatypes
    astypedict = {
        'property_name': str,
        'property_req': str,
        'property_key': str,
        'property_type': str,
        'property_description': str,
        'cde_id': int
    }
    
    nokeylist = []
    # For any column being converted to int, need to turn any NaN into 0
    df[['cde_id']] = df[['cde_id']].fillna(0)
    for key in astypedict.keys():
        if key not in df.columns:
            nokeylist.append(key)
    for key in nokeylist:
        astypedict.pop(key)
    
    df = df.astype(astypedict)
    return df


def xlNodeParse(sheetlist, mappings, xlfile, logger:logging = None):
    """Parses nodes from the source file and returns a list of nodes

    :param sheetlist: A list of all the tabs in the excel workbook
    :type sheetlist: Python list
    :param mappings: The mapping section from the config file
    :type mapping: Python dictionary
    :type xlfile:  Object from reading the excel file wtih pd.ExcelFile
    :param logger: An instantiated Python logging instance.  Defaults to None.
    :type logger: Python logging
    :return: A python list of node names
    :rtype: Python list
    """
    #if logger is not None:
    #    logger.info(f"Parsing model source file: {xlfile}")

    if len(sheetlist) == 1:
        # This is the easy one
        if logger is not None:
            logger.info(f"Parsing Excel sheet {sheetlist[0]}")
        xl_df = pd.read_excel(xlfile, sheetlist[0])
        if mappings['nodes'] in xl_df.columns:
            return trimList(xl_df[mappings['nodes']].unique().tolist())
        else:
            if logger is not None:
                logger.error(f"{mappings['nodes']} is not a valid column name in the spreadsheet")
            #print(f"{mappings['nodes']} is not a valid column name in the spreadsheet")
            sys.exit(0)
    elif len(sheetlist) > 1:
        if mappings['nodes'] == 'tab':
            #Node names are the tab names which we got as input so just give it back.
            sheetlist = trimList(sheetlist)
            if logger is not None:
                logger.info(f"Returning node list {sheetlist}")
            return sheetlist
    else:
        if logger is not None:
            logger.critical("Something has gone horribly wrong with the node parsing")
        #print("Something has gone horribly wrong with the node parsing")
        sys.exit(0)


def csvNodeParse(configs):
    """Parses a CSV file and returns a list of nodes
    :param configs: The parsed config file
    :type configs: Python dictionary
    :return: Python list of node names
    :rtype: Python list    
    """
    separators = {'tab':"\t", 'comma':","}
    source_df = pd.read_csv(configs['source_sheet_file'], sep=separators[configs['source_sheet_delimiter']])
    return trimList(source_df[configs['node']].unique().tolist())


def xlDataFramer(nodedict, xlfile, mappings, sheetlist, verbose=0, logger:logging=None):
    """Reads an Excel workbook and returns a dictionary of dataframes
    
    :param nodelist: List of nodes in the model
    :type nodelist: Python list
    :param xlfile: Excel file parsed with pd.ExcelFile
    :type xlfile: Excel object
    :param mappings: The mapping section of the parsed configuration file
    :type mappings: Python dictionary
    :return: Python dictionary.  Keys are node names, values are dataframes
    :rtype: Python dictionary"""

    final = {}
    newnodelist = []
    for lcnodename, ucnodename in nodedict.items():
        if mappings['nodes'] == 'tab':
            temp_df = pd.read_excel(xlfile, ucnodename)
            if logger is not None:
                #logger.info(f"UC Nodename: {ucnodename}\nTemp Dataframe:\n{temp_df}")
                logger.info(f"Creating a dataframe for {ucnodename}")
            if verbose >= 2:
                print(f"UC Nodename: {ucnodename}\nTemp Dataframe:\n{temp_df}\n")
            final[lcnodename] = temp_df
        else:
            temp_df = pd.read_excel(xlfile, sheetlist[0])
            node_df = temp_df[temp_df[mappings['nodes'].strip()] == ucnodename]
            if not node_df.empty:
                final[lcnodename] = node_df
                newnodelist.append(lcnodename)
    return final, newnodelist

def isReqParse(isreq):
    isreqoptions = {
        'R': 'Yes',
        'O': 'No',
        'CR': 'No',
        'DCR': 'No',
        'P': 'No',
        'nan': 'No'
    }

    if isreq in isreqoptions:
        return isreqoptions[isreq]
    else:
        return 'No'
    
def isKeyParse(iskey):
    iskeyoptions = {
        'yes': 'Yes'
    }
    if iskey in iskeyoptions:
        return iskeyoptions[iskey]
    else:
        return 'No'
    
def tagValueTranslate(tagvalue, logger:logging=None):
    """Generic lookup and translation dictionary service"""

    translations = {
        'Y': 'Yes',
        'N': 'No',
        'N - SRF': 'No',
        np.nan: 'No'
    }

    if tagvalue in translations:
        if logger is not None:
            logger.info(f"tagValueTranslate: {tagvalue} mapped to {translations[tagvalue]}")
        return translations[tagvalue]
    else:
        if logger is not None:
            logger.error(f"tagValueTranslate: {tagvalue} does not map")
        print(f"{tagvalue} does not map")
        return tagvalue


def xlTagIt(starting_info, taginfo, tagtag, tagentity, mdf, mappings=None, logger:logging=None):
    """Adds tags to things in the model
    
    :param starting_info: The dictionary of dataframes
    :type starting_info: Python dictionary of dataframse
    :param taginfo: The taginfo section of the config file
    :type taginfo: Python dictionary of lists
    :param tagtag: The dictionary key for taginfo
    :type tagtag: String
    :param tagentity: The entity type to be tagged.  Node, property, etc.
    :type tagentity: String
    :param mdf: The MDF model object
    :type mdf: MDF Model object
    :param mappings: Mappings section from the config file
    :type mappings: Python dictionary
    :return: An MDF model object
    :rtype: MDF model object"""

    if len(taginfo[tagtag]) >= 1:
            nodelist = mdf.nodes.keys()
            for node in nodelist:
                if node in starting_info.keys(): 
                    node_df = starting_info[node]
                    taglocationlist = taginfo[tagtag]
                    for taglocation in taglocationlist:
                        for tagname, location in taglocation.items():
                            if tagentity == 'node':
                                tagvalues = node_df[location].unique().tolist()
                                for tagvalue in tagvalues:
                                    mdf = crdclib.mdfAddTags(mdfmodel=mdf,objecttype=tagentity, objectkey=node, tagdict={'key': tagname, 'value': tagvalue}, logger=logger)
                            elif tagentity == 'property':
                                proplist = mdf.nodes[node].props.keys()
                                for prop in proplist:
                                    for index, row in node_df.iterrows():
                                        if row['property_name'] == prop:
                                            tagvalue = tagValueTranslate(row[location], logger=logger)
                                            mdf = crdclib.mdfAddTags(mdfmodel=mdf, objecttype=tagentity, objectkey=(node, prop), tagdict={'key': tagname, 'value': tagvalue}, logger=logger)
                            else:
                                logger.error(f"{tagentity} is not a recognized MDF object type")
                                #print(f"{tagentity} is not a recognized MDF object type")
                                sys.exit(0)

                            
    return mdf


def addStaticTags(mdf, taglist, verbose=0, logger:logging=None):
    ''' This adds tags that are provided as a list of dictionary.  Currently works just to tag node.
    :param mdf: A MDF model object that contains the elements to be tagged
    :type mdf: A MDF model object
    :param taglist: A list of dictionary.  Dictionary should be {'node':nodename, tagname:tagvalue, etc...}
    :type taglist: A python list of python dictionaries
    :param verbose: A value indicating how verbose the STDOUT output should be.  Default is 0, which is no output
    :type verbose: Integer
    :param logger: An instantiated python logger.  Default is None.
    :type logger: Python logging object
    :return: mdf object
    :rtype: mdf
    '''
    
    for tag in taglist:
        for tagname, tagvalue in tag.items():
            if tagname != 'node':
                if logger is not None:
                    logger.info(f"Static Tags on Node: {tag['node'].lower()} TagName: {tagname} TagValue: {tagvalue}")
                if verbose >= 2:
                    print(f"Datamodel: {mdf}\nNode: {tag['node'].lower()}\n TagName: {tagname}\nTagValue: {tagvalue}\n")
                mdf = crdclib.mdfAddTags(mdf, 'node', tag['node'].lower(), {'key':tagname, 'value':tagvalue}, logger=logger)
    return mdf